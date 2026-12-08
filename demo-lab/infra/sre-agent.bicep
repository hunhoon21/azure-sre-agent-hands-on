param location string
param suffix string
param deployerObjectId string
param appInsightsId string
param appInsightsAppId string
@secure()
param appInsightsConnectionString string
param tags object

var agentName = 'sre-ops-${suffix}'

var roles = {
  reader: 'acdd72a7-3385-48ef-bd42-f606fba81ae7'
  monitoringReader: '43d0d8ad-25c7-4714-9337-8ba259a9fe05'
  logAnalyticsReader: '73c42c96-874c-492b-b04d-ab87d138a893'
  sreAgentAdministrator: 'e79298df-d852-4c6d-84f9-5d13249d1e55'
}

var rgReadRoles = [
  roles.reader
  roles.monitoringReader
  roles.logAnalyticsReader
]

resource agentIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' = {
  name: 'id-${agentName}'
  location: location
  tags: tags
}

resource agentUmiRgRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for roleId in rgReadRoles: {
    name: guid(resourceGroup().id, agentIdentity.id, roleId)
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
      principalId: agentIdentity.properties.principalId
      principalType: 'ServicePrincipal'
    }
  }
]

#disable-next-line BCP081
resource agent 'Microsoft.App/agents@2025-05-01-preview' = {
  name: agentName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${agentIdentity.id}': {}
    }
  }
  properties: {
    knowledgeGraphConfiguration: {
      identity: agentIdentity.id
      managedResources: [
        resourceGroup().id
      ]
    }
    actionConfiguration: {
      accessLevel: 'Low'
      identity: agentIdentity.id
      mode: 'Review'
    }
    logConfiguration: {
      applicationInsightsConfiguration: {
        appId: appInsightsAppId
        connectionString: appInsightsConnectionString
        applicationInsightsResourceId: appInsightsId
      }
    }
    upgradeChannel: 'Stable'
    monthlyAgentUnitLimit: 2000
    defaultModel: {
      provider: 'MicrosoftFoundry'
      name: 'Automatic'
    }
    experimentalSettings: {
      EnableWorkspaceTools: true
      EnablePythonTools: true
    }
  }
  dependsOn: [
    agentUmiRgRoles
  ]
}

resource agentSystemRgRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for roleId in rgReadRoles: {
    name: guid(resourceGroup().id, agentName, 'system', roleId)
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
      principalId: agent.identity.principalId
      principalType: 'ServicePrincipal'
    }
  }
]

resource deployerSreAdmin 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(agent.id, deployerObjectId, roles.sreAgentAdministrator)
  scope: agent
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.sreAgentAdministrator)
    principalId: deployerObjectId
  }
}

output sreAgentName string = agent.name
output sreAgentId string = agent.id
output sreAgentEndpoint string = agent.properties.agentEndpoint
output agentIdentityId string = agentIdentity.id
