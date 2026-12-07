import { readFileSync, writeFileSync } from 'node:fs'

const platform = process.argv[2]
if (!['android', 'ios'].includes(platform)) throw new Error('Choose android or ios')
if (platform === 'android') {
  const path = 'android/app/src/main/AndroidManifest.xml'
  let xml = readFileSync(path, 'utf8')
  if (!xml.includes('<application')) throw new Error('AndroidManifest.xml has no application element')
  xml = xml.replace(/<application\b[^>]*>/, opening => {
    const safe = opening.replace(/\s+android:(?:allowBackup|usesCleartextTraffic)="[^"]*"/g, '')
    return safe.replace('<application', '<application android:allowBackup="false" android:usesCleartextTraffic="false"')
  })
  for (const permission of ['CAMERA', 'RECORD_AUDIO']) {
    if (!xml.includes(`android.permission.${permission}`)) {
      xml = xml.replace('<application',
        `<uses-permission android:name="android.permission.${permission}" />\n    <application`)
    }
  }
  writeFileSync(path, xml)
} else {
  const path = 'ios/App/App/Info.plist'
  let plist = readFileSync(path, 'utf8')
  if (!plist.includes('<dict>')) throw new Error('Info.plist has no root dictionary')
  for (const [key, text] of [
    ['NSCameraUsageDescription', 'Analyze exercise movement on this device when you choose live camera.'],
    ['NSMicrophoneUsageDescription', 'Record a question for local voice transcription when you choose Dictate.'],
  ]) {
    if (!plist.includes(`<key>${key}</key>`)) {
      plist = plist.replace('<dict>', `<dict>\n\t<key>${key}</key>\n\t<string>${text}</string>`)
    }
  }
  writeFileSync(path, plist)
}
