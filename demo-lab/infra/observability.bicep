param location string
param suffix string
param tags object

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'law-ops-${suffix}'
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-ops-${suffix}'
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    Request_Source: 'SreAgent'
    WorkspaceResourceId: law.id
  }
}

resource dcrVmPerf 'Microsoft.Insights/dataCollectionRules@2023-03-11' = {
  name: 'dcr-vm-perf-${suffix}'
  location: location
  tags: tags
  kind: 'Linux'
  properties: {
    description: 'Collects Linux CPU, Memory, and Disk performance counters from application and batch VMs.'
    dataSources: {
      performanceCounters: [
        {
          name: 'opsPerfCounters'
          streams: [
            'Microsoft-Perf'
          ]
          samplingFrequencyInSeconds: 30
          counterSpecifiers: [
            'Processor(*)\\% Processor Time'
            'Processor(*)\\% Idle Time'
            'Memory(*)\\% Used Memory'
            'Memory(*)\\Available MBytes Memory'
            'Logical Disk(*)\\% Used Space'
          ]
        }
      ]
    }
    destinations: {
      logAnalytics: [
        {
          name: 'opsLawDest'
          workspaceResourceId: law.id
        }
      ]
    }
    dataFlows: [
      {
        streams: [
          'Microsoft-Perf'
        ]
        destinations: [
          'opsLawDest'
        ]
      }
    ]
  }
}

output workspaceName string = law.name
output workspaceId string = law.id
output workspaceCustomerId string = law.properties.customerId
output appInsightsId string = appInsights.id
output appInsightsAppId string = appInsights.properties.AppId
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output dcrId string = dcrVmPerf.id
