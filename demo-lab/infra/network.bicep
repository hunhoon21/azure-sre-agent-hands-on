param location string
param tags object

resource nsgWorkload 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'nsg-sre-ops-workload'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'allow-outbound-https'
        properties: {
          priority: 100
          direction: 'Outbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: '*'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '443'
        }
      }
      {
        name: 'allow-outbound-mysql'
        properties: {
          priority: 110
          direction: 'Outbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: '*'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '3306'
        }
      }
    ]
  }
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-sre-ops-lab'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        '10.80.0.0/16'
      ]
    }
    subnets: [
      {
        name: 'snet-workload'
        properties: {
          addressPrefix: '10.80.1.0/24'
          networkSecurityGroup: {
            id: nsgWorkload.id
          }
        }
      }
      {
        name: 'snet-data'
        properties: {
          addressPrefix: '10.80.2.0/24'
        }
      }
    ]
  }
}

output vnetId string = vnet.id
output workloadSubnetId string = vnet.properties.subnets[0].id
output dataSubnetId string = vnet.properties.subnets[1].id
