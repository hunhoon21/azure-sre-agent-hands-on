param location string
param suffix string
param adminUsername string
@secure()
param adminPassword string
param clientIpAddress string
param workspaceId string
param tags object

var serverName = 'mysql-ops-${suffix}'
var databaseName = 'app_live_ops'

resource mysqlServer 'Microsoft.DBforMySQL/flexibleServers@2023-12-30' = {
  name: serverName
  location: location
  tags: union(tags, {
    role: 'app-primary-db'
    scaleProfile: 'scale-up-candidate'
  })
  sku: {
    name: 'Standard_B2ms'
    tier: 'Burstable'
  }
  properties: {
    version: '8.0.21'
    administratorLogin: adminUsername
    administratorLoginPassword: adminPassword
    storage: {
      storageSizeGB: 64
      iops: 600
      autoGrow: 'Enabled'
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
    network: {
      publicNetworkAccess: 'Enabled'
    }
  }
}

resource fwAllowAzure 'Microsoft.DBforMySQL/flexibleServers/firewallRules@2023-12-30' = {
  parent: mysqlServer
  name: 'allow-azure-services'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource fwAllowClient 'Microsoft.DBforMySQL/flexibleServers/firewallRules@2023-12-30' = if (clientIpAddress != '0.0.0.0') {
  parent: mysqlServer
  name: 'allow-deployer-ip'
  properties: {
    startIpAddress: clientIpAddress
    endIpAddress: clientIpAddress
  }
}

resource paramSlowQueryLog 'Microsoft.DBforMySQL/flexibleServers/configurations@2023-12-30' = {
  parent: mysqlServer
  name: 'slow_query_log'
  properties: {
    value: 'ON'
    source: 'user-override'
  }
}

resource paramLongQueryTime 'Microsoft.DBforMySQL/flexibleServers/configurations@2023-12-30' = {
  parent: mysqlServer
  name: 'long_query_time'
  properties: {
    value: '1'
    source: 'user-override'
  }
  dependsOn: [
    paramSlowQueryLog
  ]
}

resource paramLogNoIndex 'Microsoft.DBforMySQL/flexibleServers/configurations@2023-12-30' = {
  parent: mysqlServer
  name: 'log_queries_not_using_indexes'
  properties: {
    value: 'ON'
    source: 'user-override'
  }
  dependsOn: [
    paramLongQueryTime
  ]
}

resource paramLogOutput 'Microsoft.DBforMySQL/flexibleServers/configurations@2023-12-30' = {
  parent: mysqlServer
  name: 'log_output'
  properties: {
    value: 'FILE'
    source: 'user-override'
  }
  dependsOn: [
    paramLogNoIndex
  ]
}

resource db 'Microsoft.DBforMySQL/flexibleServers/databases@2023-12-30' = {
  parent: mysqlServer
  name: databaseName
  properties: {
    charset: 'utf8mb4'
    collation: 'utf8mb4_0900_ai_ci'
  }
}

resource diagSettings 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-mysql-to-law'
  scope: mysqlServer
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'MySqlSlowLogs'
        enabled: true
      }
      {
        category: 'MySqlAuditLogs'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

output mysqlServerName string = mysqlServer.name
output mysqlServerId string = mysqlServer.id
output mysqlFqdn string = mysqlServer.properties.fullyQualifiedDomainName
output mysqlDatabaseName string = db.name
