// Small fixes to third-party Capacitor plugins so they build with the current Android Gradle plugin.
// Runs automatically after npm install / npm ci.
const fs = require('fs');
const fixes = [
  ['node_modules/@capacitor-community/contacts/android/build.gradle', [["proguard-android.txt'", "proguard-android-optimize.txt'"], ['proguard-android.txt"', 'proguard-android-optimize.txt"']]],
];
for (const [file, reps] of fixes) {
  if (!fs.existsSync(file)) continue;
  let s = fs.readFileSync(file, 'utf8'), t = s;
  for (const [a, b] of reps) t = t.split(a).join(b);
  if (t !== s) { fs.writeFileSync(file, t); console.log('patched', file); }
}
