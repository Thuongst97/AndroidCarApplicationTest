#!/usr/bin/env bash
# Builds the three demo APKs into demo-app/build. Needs ANDROID_HOME with a platform and build-tools, and a JDK.
#   a       first layout
#   b       the same app with another layout and other view structure
#   broken  like a, but the "+" button does nothing
set -euo pipefail
cd "$(dirname "$0")"
TOOLS=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
JAR=$(ls -d "$ANDROID_HOME"/platforms/android-*/android.jar | sort -V | tail -1)
rm -rf build && mkdir build
keytool -genkeypair -keystore build/debug.jks -storepass android -alias debug -dname CN=Debug -keyalg RSA -validity 9999 2>/dev/null
build() {
  local name=$1 layout=$2 config=$3 dir=build/$1
  mkdir -p "$dir/classes"
  "$TOOLS/aapt2" compile --dir "$layout" -o "$dir/layout.zip"
  "$TOOLS/aapt2" compile --dir "$config" -o "$dir/config.zip"
  "$TOOLS/aapt2" link -I "$JAR" --manifest AndroidManifest.xml --java "$dir" -o "$dir/app.apk" "$dir/layout.zip" "$dir/config.zip"
  javac -nowarn --release 11 -cp "$JAR" -d "$dir/classes" $(find src "$dir" -name '*.java')
  "$TOOLS/d8" --min-api 28 --lib "$JAR" --output "$dir" $(find "$dir/classes" -name '*.class')
  (cd "$dir" && zip -qj app.apk classes.dex)
  "$TOOLS/zipalign" -f 4 "$dir/app.apk" "build/climate-$name.apk"
  "$TOOLS/apksigner" sign --ks build/debug.jks --ks-pass pass:android "build/climate-$name.apk"
  rm -rf "$dir" "build/climate-$name.apk.idsig"
}
build a layout-a config-ok
build b layout-b config-ok
build broken layout-a config-broken
ls build/*.apk
