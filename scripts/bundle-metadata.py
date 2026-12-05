"""Generate versioned plists and a clean Xcode widget target."""
from pathlib import Path
import plistlib
import sys

work, version = Path(sys.argv[1]), sys.argv[2]
bundle = "app.mellon.transcriber"
revision = str(sum(int(part) * factor for part, factor in zip(version.split("."), (10000, 100, 1))))

def write(path, fields):
    with path.open("wb") as stream:
        plistlib.dump(fields, stream, sort_keys=False)

write(work / "Widget-Info.plist", {
    "NSExtension": {"NSExtensionPointIdentifier": "com.apple.widgetkit-extension"}
})
write(work / "Widget.entitlements", {"com.apple.security.app-sandbox": True})
write(work / "Mellon.app/Contents/Info.plist", {
    "CFBundleIdentifier": bundle, "CFBundleExecutable": "Mellon",
    "CFBundleName": "Mellon", "CFBundleDisplayName": "Mellon",
    "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundleDevelopmentRegion": "en", "CFBundleIconFile": "MellonLogo",
    "CFBundleShortVersionString": version, "CFBundleVersion": revision,
    "LSMinimumSystemVersion": "26.0", "NSHighResolutionCapable": True,
    "NSMicrophoneUsageDescription": "Mellon captures audio from the BlackHole virtual input while recording.",
    "CFBundleURLTypes": [{"CFBundleURLName": bundle, "CFBundleURLSchemes": ["mellon"]}],
})

project = work / "MellonWidget.xcodeproj"
project.mkdir()
objects = {}
def ident(n):
    return f"{n:024X}"
def ids(*ns):
    return [ident(n) for n in ns]
def add(n, isa, **fields):
    objects[ident(n)] = {"isa": isa, **fields}

add(1, "PBXProject", buildConfigurationList=ident(8), compatibilityVersion="Xcode 14.0",
    developmentRegion="en", knownRegions=["en", "Base"], mainGroup=ident(2),
    productRefGroup=ident(3), projectDirPath="", projectRoot="", targets=ids(4))
add(2, "PBXGroup", children=ids(6, 3), sourceTree="<group>")
add(3, "PBXGroup", children=ids(7), name="Products", sourceTree="<group>")
add(4, "PBXNativeTarget", buildConfigurationList=ident(9), buildPhases=ids(5), buildRules=[],
    dependencies=[], name="MellonWidget", productName="MellonWidget", productReference=ident(7),
    productType="com.apple.product-type.app-extension")
add(5, "PBXSourcesBuildPhase", buildActionMask="2147483647", files=ids(12), runOnlyForDeploymentPostprocessing="0")
add(6, "PBXFileReference", lastKnownFileType="sourcecode.swift", path="Widget.swift", sourceTree="<group>")
add(7, "PBXFileReference", explicitFileType="wrapper.app-extension", includeInIndex="0",
    path="MellonWidget.appex", sourceTree="BUILT_PRODUCTS_DIR")
add(8, "XCConfigurationList", buildConfigurations=ids(10), defaultConfigurationIsVisible="0", defaultConfigurationName="Release")
add(9, "XCConfigurationList", buildConfigurations=ids(11), defaultConfigurationIsVisible="0", defaultConfigurationName="Release")
add(10, "XCBuildConfiguration", buildSettings={"SDKROOT": "macosx", "MACOSX_DEPLOYMENT_TARGET": "26.0"}, name="Release")
add(11, "XCBuildConfiguration", buildSettings={
    "PRODUCT_NAME": "$(TARGET_NAME)", "PRODUCT_BUNDLE_IDENTIFIER": bundle + ".widget",
    "SWIFT_VERSION": "5.0", "SWIFT_OPTIMIZATION_LEVEL": "-O", "SKIP_INSTALL": "YES",
    "CODE_SIGN_STYLE": "Manual", "CODE_SIGN_IDENTITY": "-", "CODE_SIGN_ENTITLEMENTS": "Widget.entitlements",
    "ENABLE_APP_SANDBOX": "YES", "ENABLE_HARDENED_RUNTIME": "YES", "APPLICATION_EXTENSION_API_ONLY": "YES",
    "GENERATE_INFOPLIST_FILE": "YES", "INFOPLIST_FILE": "Widget-Info.plist",
    "INFOPLIST_KEY_CFBundleDisplayName": "Mellon", "MARKETING_VERSION": version,
    "CURRENT_PROJECT_VERSION": revision, "LD_RUNPATH_SEARCH_PATHS":
        "$(inherited) @executable_path/../Frameworks @executable_path/../../../../Frameworks",
}, name="Release")
add(12, "PBXBuildFile", fileRef=ident(6))
write(project / "project.pbxproj", {
    "archiveVersion": "1", "classes": {}, "objectVersion": "56", "objects": objects, "rootObject": ident(1)
})
