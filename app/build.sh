#!/bin/zsh
# Build and sign DrivePinner.app (menu bar app + launchd roles + bundled Python core) with
# DrivePinnerFinder.appex (Finder Sync extension) into app/build/.
#   ./build.sh             build only
#   ./build.sh --install   also copy to /Applications and register the Finder extension
set -euo pipefail
cd "${0:A:h}"
INSTALL=0
for a in "$@"; do
  case $a in
    --install) INSTALL=1 ;;
    *) echo "usage: $0 [--install]" >&2; exit 2 ;;
  esac
done
# signing: SIGN_IDENTITY env, else the first Developer ID in the keychain, else ad-hoc ("-", local use only)
IDENTITY="${SIGN_IDENTITY:-$(security find-identity -v -p codesigning 2>/dev/null | sed -n 's/.*"\(Developer ID Application:[^"]*\)".*/\1/p' | head -1)}"
IDENTITY="${IDENTITY:--}"
echo "signing with: ${IDENTITY%%\(*}"
OUT=build/DrivePinner.app
EXT=$OUT/Contents/PlugIns/DrivePinnerFinder.appex
DEST="/Applications/DrivePinner.app"
EXT_ID=com.fxerkan.drivepinner.finder

# an earlier build copy may be registered with pluginkit: drop it before deleting the folder
[[ -d $EXT ]] && pluginkit -r "$PWD/$EXT" 2>/dev/null || true
rm -rf build && mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources" "$EXT/Contents/MacOS"

# host app: menu bar icon + exec of the bundled core for launchd (see main.swift)
swiftc -O main.swift MenuIcon.swift -framework Cocoa -framework UserNotifications -o "$OUT/Contents/MacOS/DrivePinner"
swiftc -O -application-extension -module-name DrivePinnerFinder FinderSync.swift BadgeArt.swift \
  -framework Cocoa -framework FinderSync -Xlinker -e -Xlinker _NSExtensionMain \
  -o "$EXT/Contents/MacOS/DrivePinnerFinder"

cp Info-app.plist "$OUT/Contents/Info.plist"
cp Info-ext.plist "$EXT/Contents/Info.plist"
# one version for everything: VERSION at the repo root (the web UI reads the bundled copy)
VERSION=$(<../VERSION)
for plist in "$OUT/Contents/Info.plist" "$EXT/Contents/Info.plist"; do
  /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$plist"
done
cp ../VERSION "$OUT/Contents/Resources/VERSION"
cp Resources/DrivePinner.icns "$OUT/Contents/Resources/"

# self-contained: the Python core (and web UI assets) ship inside the bundle
CORE=$OUT/Contents/Resources/core
mkdir -p "$CORE"
cp ../core/*.py ../core/oauth_clients.json "$CORE/"
[[ -d ../core/web ]] && rsync -a --exclude __pycache__ --exclude '*.pyc' --exclude .DS_Store ../core/web "$CORE/"

# libfuse-t with local lock/flock for rclone (DP-68): service.py points CGOFUSE_LIBFUSE_PATH at it
if [[ -e /usr/local/lib/libfuse-t.dylib ]]; then
  mkdir -p "$OUT/Contents/Resources/lib"
  clang -dynamiclib -O2 -arch arm64 -arch x86_64 -I"/Library/Application Support/fuse-t/include/fuse" fuselock.c \
    -Wl,-reexport_library,/usr/local/lib/libfuse-t.dylib -Wl,-rpath,/usr/local/lib -o "$OUT/Contents/Resources/lib/libdpfuse.dylib"
  codesign --force --timestamp=none -s "$IDENTITY" "$OUT/Contents/Resources/lib/libdpfuse.dylib"
fi

codesign --force --options runtime --timestamp=none --entitlements ext.entitlements -s "$IDENTITY" "$EXT"
codesign --force --options runtime --timestamp=none -s "$IDENTITY" "$OUT"
codesign --verify --deep --strict "$OUT"
echo "built $PWD/$OUT"

(( INSTALL )) || exit 0

pluginkit -r "$DEST/Contents/PlugIns/DrivePinnerFinder.appex" 2>/dev/null || true
rm -rf "$DEST" && cp -R "$OUT" "$DEST"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$DEST"
pluginkit -a "$DEST/Contents/PlugIns/DrivePinnerFinder.appex"
pluginkit -e use -i $EXT_ID
# macOS auto-registers extensions of any app bundle it finds: a leftover build copy would replace
# the /Applications one and Finder then shows no DrivePinner menu items
pluginkit -r "$PWD/$EXT" 2>/dev/null || true
rm -rf build
pluginkit -m -v -i $EXT_ID
