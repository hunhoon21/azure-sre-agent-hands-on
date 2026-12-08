targetScope = 'resourceGroup'

@description('Azure region for all resources (eastus2 recommended for full VM/MySQL/SRE Agent SKU availability).')
param location string = resourceGroup().location

@description('Short unique alphanumeric suffix for globally unique resource names.')
@minLength(4)
@maxLength(8)
param suffix string = take(uniqueString(resourceGroup().id), 6)

@description('Administrator username for Linux VMs and MySQL Flexible Server.')
param adminUsername string = 'sreops'

@secure()
@description('Administrator password for Linux VMs and MySQL Flexible Server.')
param adminPassword string

@description('Entra ID Object ID of the deployer (granted SRE Agent Administrator).')
param deployerObjectId string

@description('Deployer public IPv4 address allowed through MySQL Flexible Server firewall.')
param clientIpAddress string = '0.0.0.0'

@description('Optional webhook URI for Azure Monitor Action Group (e.g., SRE Agent HTTP Trigger URL).')
param sreWebhookUri string = ''

@description('Whether to deploy sample alerts during initial provisioning (false by default so alerts are registered via Step 1 migration).')
param deployAlerts bool = false

@description('Common resource tags.')
param tags object = {
  workload: 'azure-sre-agent-hands-on'
  environment: 'demo-lab'
  managedBy: 'bicep'
}

module network 'network.bicep' = {
  name: 'sre-ops-network'
  params: {
    location: location
    tags: tags
  }
}

module observability 'observability.bicep' = {
  name: 'sre-ops-observability'
  params: {
    location: location
    suffix: suffix
    tags: tags
  }
}

module mysql 'mysql.bicep' = {
  name: 'sre-ops-mysql'
  params: {
    location: location
    suffix: suffix
    adminUsername: adminUsername
    adminPassword: adminPassword
    clientIpAddress: clientIpAddress
    workspaceId: observability.outputs.workspaceId
    tags: tags
  }
}

module compute 'compute.bicep' = {
  name: 'sre-ops-compute'
  params: {
    location: location
    subnetId: network.outputs.workloadSubnetId
    adminUsername: adminUsername
    adminPassword: adminPassword
    dcrId: observability.outputs.dcrId
    tags: tags
  }
}

module sreAgent 'sre-agent.bicep' = {
  name: 'sre-ops-agent'
  params: {
    location: location
    suffix: suffix
    deployerObjectId: deployerObjectId
    appInsightsId: observability.outputs.appInsightsId
    appInsightsAppId: observability.outputs.appInsightsAppId
    appInsightsConnectionString: observability.outputs.appInsightsConnectionString
    tags: tags
  }
}

module alerts 'alerts.bicep' = if (deployAlerts) {
  name: 'sre-ops-alerts'
  params: {
    location: location
    workspaceId: observability.outputs.workspaceId
    peakVmId: compute.outputs.peakVmId
    peakVmName: compute.outputs.peakVmName
    mysqlServerId: mysql.outputs.mysqlServerId
    mysqlServerName: mysql.outputs.mysqlServerName
    sreWebhookUri: sreWebhookUri
    tags: tags
  }
}

output location string = location
output suffix string = suffix
output workspaceName string = observability.outputs.workspaceName
output workspaceId string = observability.outputs.workspaceId
output workspaceCustomerId string = observability.outputs.workspaceCustomerId
output mysqlServerName string = mysql.outputs.mysqlServerName
output mysqlServerId string = mysql.outputs.mysqlServerId
output mysqlFqdn string = mysql.outputs.mysqlFqdn
output mysqlDatabaseName string = mysql.outputs.mysqlDatabaseName
output peakVmName string = compute.outputs.peakVmName
output peakVmId string = compute.outputs.peakVmId
output idleVmName string = compute.outputs.idleVmName
output idleVmId string = compute.outputs.idleVmId
output sreAgentName string = sreAgent.outputs.sreAgentName
output sreAgentEndpoint string = sreAgent.outputs.sreAgentEndpoint
output actionGroupName string = deployAlerts ? alerts.outputs.actionGroupName : ''
output actionGroupId string = deployAlerts ? alerts.outputs.actionGroupId : ''
output alertRuleNames array = deployAlerts ? alerts.outputs.alertRuleNames : []
