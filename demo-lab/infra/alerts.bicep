param location string
param workspaceId string
param peakVmId string
param peakVmName string
param mysqlServerId string
param mysqlServerName string
param sreWebhookUri string = ''
param tags object

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-sre-ops'
  location: 'Global'
  tags: tags
  properties: {
    groupShortName: 'sreopsag'
    enabled: true
    webhookReceivers: empty(sreWebhookUri) ? [] : [
      {
        name: 'sre-agent-http-trigger'
        serviceUri: sreWebhookUri
        useCommonAlertSchema: true
      }
    ]
  }
}

resource alertVmCpuHigh 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-app-worker-cpu-high'
  location: 'Global'
  tags: tags
  properties: {
    description: '피크 앱 워커 VM(vm-app-peak-01) CPU 사용률 75% 초과 감지'
    severity: 1
    enabled: true
    scopes: [
      peakVmId
    ]
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'HighCpuCriteria'
          criterionType: 'StaticThresholdCriterion'
          metricName: 'Percentage CPU'
          metricNamespace: 'Microsoft.Compute/virtualMachines'
          operator: 'GreaterThan'
          threshold: 75
          timeAggregation: 'Average'
        }
      ]
    }
    autoMitigate: false
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
}

resource alertMysqlCpuHigh 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-mysql-cpu-high'
  location: 'Global'
  tags: tags
  properties: {
    description: 'MySQL Flexible Server CPU 사용률 55% 초과 감지 (슬로우 쿼리 급증)'
    severity: 1
    enabled: true
    scopes: [
      mysqlServerId
    ]
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'MysqlCpuCriteria'
          criterionType: 'StaticThresholdCriterion'
          metricName: 'cpu_percent'
          metricNamespace: 'Microsoft.DBforMySQL/flexibleServers'
          operator: 'GreaterThan'
          threshold: 55
          timeAggregation: 'Average'
        }
      ]
    }
    autoMitigate: false
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
}

resource alertSlowQuerySurge 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = {
  name: 'alert-mysql-slowquery-surge'
  location: location
  kind: 'LogAlert'
  tags: tags
  properties: {
    displayName: '[App-DB] MySQL Slow Query Surge Detected'
    description: 'Log Analytics AzureDiagnostics(MySqlSlowLogs)에서 5분 내 1초 이상 슬로우 쿼리가 3건 초과 발생 시 경보 발화'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT5M'
    scopes: [
      workspaceId
    ]
    targetResourceTypes: [
      'Microsoft.OperationalInsights/workspaces'
    ]
    autoMitigate: false
    skipQueryValidation: true
    criteria: {
      allOf: [
        {
          query: 'AzureDiagnostics | where Category == "MySqlSlowLogs" | summarize SlowQueryCount = count()'
          metricMeasureColumn: 'SlowQueryCount'
          operator: 'GreaterThan'
          threshold: 3
          timeAggregation: 'Maximum'
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroup.id
      ]
    }
  }
}

output actionGroupName string = actionGroup.name
output actionGroupId string = actionGroup.id
output alertRuleNames array = [
  alertVmCpuHigh.name
  alertMysqlCpuHigh.name
  alertSlowQuerySurge.name
]
output targets object = {
  peakVmName: peakVmName
  mysqlServerName: mysqlServerName
}
