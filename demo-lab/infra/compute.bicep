param location string
param subnetId string
param adminUsername string
@secure()
param adminPassword string
param dcrId string
param tags object

var vms = [
  {
    name: 'vm-app-peak-01'
    size: 'Standard_D2ads_v6'
    role: 'app-peak-worker'
    scaleProfile: 'scale-up-candidate'
    computerName: 'apppeak01'
  }
  {
    name: 'vm-batch-idle-01'
    size: 'Standard_D4ds_v7'
    role: 'batch-idle-worker'
    scaleProfile: 'scale-down-candidate'
    computerName: 'batchidle01'
  }
]

resource nics 'Microsoft.Network/networkInterfaces@2024-05-01' = [
  for vm in vms: {
    name: '${vm.name}-nic'
    location: location
    tags: tags
    properties: {
      ipConfigurations: [
        {
          name: 'ipconfig1'
          properties: {
            subnet: {
              id: subnetId
            }
            privateIPAllocationMethod: 'Dynamic'
          }
        }
      ]
    }
  }
]

resource linuxVms 'Microsoft.Compute/virtualMachines@2024-07-01' = [
  for (vm, i) in vms: {
    name: vm.name
    location: location
    tags: union(tags, {
      role: vm.role
      scaleProfile: vm.scaleProfile
    })
    identity: {
      type: 'SystemAssigned'
    }
    properties: {
      hardwareProfile: {
        vmSize: vm.size
      }
      storageProfile: {
        imageReference: {
          publisher: 'Canonical'
          offer: 'ubuntu-24_04-lts'
          sku: 'server'
          version: 'latest'
        }
        osDisk: {
          name: '${vm.name}-osdisk'
          createOption: 'FromImage'
          managedDisk: {
            storageAccountType: 'StandardSSD_LRS'
          }
          deleteOption: 'Delete'
        }
      }
      osProfile: {
        computerName: vm.computerName
        adminUsername: adminUsername
        adminPassword: adminPassword
        linuxConfiguration: {
          disablePasswordAuthentication: false
          provisionVMAgent: true
        }
      }
      networkProfile: {
        networkInterfaces: [
          {
            id: nics[i].id
            properties: {
              deleteOption: 'Delete'
            }
          }
        ]
      }
      diagnosticsProfile: {
        bootDiagnostics: {
          enabled: true
        }
      }
    }
  }
]

resource amaExtensions 'Microsoft.Compute/virtualMachines/extensions@2024-07-01' = [
  for (vm, i) in vms: {
    parent: linuxVms[i]
    name: 'AzureMonitorLinuxAgent'
    location: location
    properties: {
      publisher: 'Microsoft.Azure.Monitor'
      type: 'AzureMonitorLinuxAgent'
      typeHandlerVersion: '1.33'
      autoUpgradeMinorVersion: true
      enableAutomaticUpgrade: true
    }
  }
]

resource dcrAssociations 'Microsoft.Insights/dataCollectionRuleAssociations@2023-03-11' = [
  for (vm, i) in vms: {
    name: 'dcra-${vm.name}'
    scope: linuxVms[i]
    properties: {
      dataCollectionRuleId: dcrId
    }
    dependsOn: [
      amaExtensions[i]
    ]
  }
]

output peakVmName string = linuxVms[0].name
output peakVmId string = linuxVms[0].id
output idleVmName string = linuxVms[1].name
output idleVmId string = linuxVms[1].id
