// ShineEye on Azure: Container Apps (bot always on, hunter always on), Blob and Files storage,
// Key Vault for secrets, Log Analytics for logs, and a private registry for the image.
//
// Deploy in two passes (see docs/azure.md):
//   1. deployApps=false  creates the platform; then put the secrets into Key Vault.
//   2. deployApps=true   adds the bot and hunter apps, which read those secrets.
// Every name and the region are parameters. No secret is ever passed in or stored here:
// apps read secrets from Key Vault with a managed identity.

targetScope = 'resourceGroup'

@description('Azure region for every resource.')
param location string = resourceGroup().location

@description('Short lowercase prefix used to build default resource names.')
@minLength(3)
@maxLength(11)
param prefix string = 'shineeye'

@description('Suffix that keeps globally unique names (storage, registry, Key Vault) unique.')
param suffix string = uniqueString(resourceGroup().id)

param logAnalyticsName string = '${prefix}-logs'
param identityName string = '${prefix}-identity'
param storageAccountName string = toLower(take('${prefix}${suffix}', 24))
param fileShareName string = 'shineeye-data'
param evidenceContainerName string = 'evidence'
param keyVaultName string = toLower(take('${prefix}-kv-${suffix}', 24))
param registryName string = toLower(take('${prefix}acr${suffix}', 50))
param environmentName string = '${prefix}-env'
param botAppName string = '${prefix}-bot'
param hunterAppName string = '${prefix}-hunter'

@description('Days to keep logs. Logs hold no phone numbers or message text, only operational events.')
@minValue(30)
@maxValue(730)
param logRetentionDays int = 30

@description('Second pass: create the bot and hunter apps. Needs the image in the registry and the secrets in Key Vault.')
param deployApps bool = false

@description('Image tag in the registry, e.g. a git commit hash. Required when deployApps is true.')
param imageTag string = ''

@description('Image name inside the registry.')
param imageRepository string = 'shineeye'

@description('Self-hosted Certificate Transparency feed run next to the hunter (public data only).')
param certstreamImage string = 'docker.io/0rickyy0/certstream-server-go:latest'

@description('Mirror flagged domains, scans and takedowns to the Supabase dashboard from the hunter.')
param enableSupabaseSync bool = true

@description('Seconds between syncs to Supabase when enableSupabaseSync is true.')
@minValue(60)
param syncEverySeconds int = 600

@description('Graph API version for the WhatsApp Cloud API.')
param whatsappApiVersion string = 'v21.0'

@description('Bot reply mode. Keep voice+text: voice notes are a core feature.')
@allowed(['voice+text', 'voice', 'text'])
param botReplyMode string = 'voice+text'

@description('CPU cores and memory for the bot. Allowed Consumption pairs: 0.5/1Gi, 0.75/1.5Gi, 1.0/2Gi ...')
param botCpu string = '0.5'
param botMemory string = '1Gi'

@description('CPU and memory for the hunter container. Hunter plus feed must add up to an allowed pair.')
param hunterCpu string = '0.25'
param hunterMemory string = '0.5Gi'
param certstreamCpu string = '0.25'
param certstreamMemory string = '0.5Gi'

var tags = {
  project: 'shineeye'
}

// Built-in role definition ids.
var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
}

// Key Vault secret names. Values are set by hand with `az keyvault secret set` (docs/azure.md).
var botSecretNames = [
  'whatsapp-access-token'
  'whatsapp-phone-number-id'
  'whatsapp-app-secret'
  'whatsapp-verify-token'
  'shineeye-hash-salt'
]
var syncSecretNames = [
  'supabase-url'
  'supabase-service-role-key'
]

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: logRetentionDays
  }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    // Container Apps mounts Azure Files with the account key, so shared key access stays on.
    allowSharedKeyAccess: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource fileService 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

// Working files: SQLite databases, screenshots, packs, model cache. Mounted at /data.
resource share 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: fileService
  name: fileShareName
  properties: {
    shareQuota: 20
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

// Screenshots and evidence pack PDFs. Private: nothing is publicly listable.
resource evidence 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: evidenceContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: registryName
  location: location
  tags: tags
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: false
  }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, roles.acrPull)
  scope: registry
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

resource secretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, identity.id, roles.keyVaultSecretsUser)
  scope: vault
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}

resource blobWriter 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, identity.id, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource environmentShare 'Microsoft.App/managedEnvironments/storages@2024-03-01' = {
  parent: environment
  name: fileShareName
  properties: {
    azureFile: {
      accountName: storage.name
      accountKey: storage.listKeys().keys[0].value
      shareName: share.name
      accessMode: 'ReadWrite'
    }
  }
}

var image = '${registry.properties.loginServer}/${imageRepository}:${imageTag}'
var dataVolume = {
  name: 'data'
  storageType: 'AzureFile'
  storageName: environmentShare.name
  // The image runs as uid 10001; SMB mounts otherwise belong to root.
  mountOptions: 'uid=10001,gid=10001,dir_mode=0750,file_mode=0640'
}
var dataMount = [
  {
    volumeName: 'data'
    mountPath: '/data'
  }
]
var registries = [
  {
    server: registry.properties.loginServer
    identity: identity.id
  }
]

resource bot 'Microsoft.App/containerApps@2024-03-01' = if (deployApps) {
  name: botAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: registries
      secrets: [for name in botSecretNames: {
        name: name
        keyVaultUrl: '${vault.properties.vaultUri}secrets/${name}'
        identity: identity.id
      }]
    }
    template: {
      containers: [
        {
          name: 'bot'
          image: image
          args: ['bot']
          resources: {
            cpu: json(botCpu)
            memory: botMemory
          }
          env: [
            { name: 'WHATSAPP_ACCESS_TOKEN', secretRef: 'whatsapp-access-token' }
            { name: 'WHATSAPP_PHONE_NUMBER_ID', secretRef: 'whatsapp-phone-number-id' }
            { name: 'WHATSAPP_APP_SECRET', secretRef: 'whatsapp-app-secret' }
            { name: 'WHATSAPP_VERIFY_TOKEN', secretRef: 'whatsapp-verify-token' }
            { name: 'SHINEEYE_HASH_SALT', secretRef: 'shineeye-hash-salt' }
            { name: 'WHATSAPP_API_VERSION', value: whatsappApiVersion }
            { name: 'SHINEEYE_BOT_REPLY', value: botReplyMode }
            { name: 'PORT', value: '8000' }
          ]
          volumeMounts: dataMount
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8000
              }
              initialDelaySeconds: 10
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health'
                port: 8000
              }
              periodSeconds: 10
            }
          ]
        }
      ]
      // Exactly one replica: rate limits and duplicate-message tracking are kept in memory.
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [dataVolume]
    }
  }
  dependsOn: [acrPull, secretsUser]
}

var hunterSyncEnv = enableSupabaseSync ? [
  { name: 'SUPABASE_URL', secretRef: 'supabase-url' }
  { name: 'SUPABASE_SERVICE_ROLE_KEY', secretRef: 'supabase-service-role-key' }
  { name: 'SHINEEYE_SYNC_EVERY', value: string(syncEverySeconds) }
] : []

// Always-on background service (no ingress): Container Apps jobs are for tasks that finish.
resource hunter 'Microsoft.App/containerApps@2024-03-01' = if (deployApps) {
  name: hunterAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      registries: registries
      secrets: [for name in (enableSupabaseSync ? syncSecretNames : []): {
        name: name
        keyVaultUrl: '${vault.properties.vaultUri}secrets/${name}'
        identity: identity.id
      }]
    }
    template: {
      containers: [
        {
          name: 'hunter'
          image: image
          args: ['hunter']
          resources: {
            cpu: json(hunterCpu)
            memory: hunterMemory
          }
          env: concat([
            // The feed runs as a sidecar in the same app, reachable on localhost.
            { name: 'CERTSTREAM_URL', value: 'ws://localhost:8080/domains-only' }
          ], hunterSyncEnv)
          volumeMounts: dataMount
        }
        {
          name: 'certstream'
          image: certstreamImage
          resources: {
            cpu: json(certstreamCpu)
            memory: certstreamMemory
          }
        }
      ]
      // One hunter: two would write the same SQLite file.
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [dataVolume]
    }
  }
  dependsOn: [acrPull, secretsUser]
}

output registryLoginServer string = registry.properties.loginServer
output registryName string = registry.name
output keyVaultName string = vault.name
output storageAccountName string = storage.name
output evidenceContainer string = evidence.name
output environmentName string = environment.name
output botUrl string = deployApps ? 'https://${bot.properties.configuration.ingress.fqdn}' : ''
output webhookUrl string = deployApps ? 'https://${bot.properties.configuration.ingress.fqdn}/webhook' : ''
