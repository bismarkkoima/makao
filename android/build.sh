#!/bin/sh
# Builds a signed APK with plain Android tools, no Gradle needed.
# Debian/Ubuntu: apt install aapt apksigner dalvik-exchange zipalign android-sdk-platform-23 default-jdk
# Signing: set KEYSTORE and KEYPASS. Keep that file: updates only install over an app signed with the same key.
set -e
cd "$(dirname "$0")"
JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
: "${KEYSTORE:?Set KEYSTORE to your signing key file}" "${KEYPASS:?Set KEYPASS to its password}"
export KEYPASS
rm -rf build && mkdir -p build/classes build/gen
aapt package -f -m -J build/gen -M AndroidManifest.xml -S res -I "$JAR"
javac -nowarn -Xlint:-options -source 8 -target 8 -bootclasspath "$JAR" -encoding UTF-8 -d build/classes $(find src build/gen -name '*.java')
dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/classes
aapt package -f -0 arsc -M AndroidManifest.xml -S res -A assets -I "$JAR" -F build/raw.apk
(cd build && aapt add raw.apk classes.dex >/dev/null)
zipalign -f -p 4 build/raw.apk build/aligned.apk
apksigner sign --ks "$KEYSTORE" --ks-pass env:KEYPASS --out build/Makao-Receipts.apk build/aligned.apk
echo "Built build/Makao-Receipts.apk"
