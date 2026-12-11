// Example parameters. Every value here is a name or a setting, never a secret.
// Secrets go into Key Vault with `az keyvault secret set` (docs/azure.md).
using 'main.bicep'

param prefix = 'shineeye'
param accessMode = 'keyVaultRbac'
param deployApps = false
param deployDashboard = true
param imageTag = ''
param enableSupabaseSync = true
param syncEverySeconds = 600
