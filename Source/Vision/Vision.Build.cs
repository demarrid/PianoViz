using System.IO;
using UnrealBuildTool;

public class Vision : ModuleRules
{
	public Vision(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		// Make all subdirectories (Actors/, Components/, UI/, etc.) resolvable
		// from a simple #include "Actors/PianoKeyActor.h" style path.
		PublicIncludePaths.Add(ModuleDirectory);

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"MIDIDevice",
			"UMG",
			"Slate",
			"SlateCore",
			"XmlParser",
			"Niagara",
		});

		// The one switch for the maintainer's private experiments: the model trained on recordings of pianists, the
		// sounds fitted to recordings, and the panels that study them. Off unless Private/ENABLED exists, which Git
		// ignores and Tools/Private/Keep-Private.ps1 writes. A packaged game never has them, whatever the folder holds.
		string Switch = Path.Combine(ModuleDirectory, "..", "..", "Private", "ENABLED");
		bool bPrivate = Target.Type == TargetType.Editor && Target.Configuration != UnrealTargetConfiguration.Shipping && File.Exists(Switch);
		if (bPrivate) ExternalDependencies.Add(Switch);
		PublicDefinitions.Add("VISION_PRIVATE=" + (bPrivate ? "1" : "0"));

		if (Target.bBuildEditor)
		{
			PrivateDependencyModuleNames.AddRange(new[] { "MeshDescription", "StaticMeshDescription", "MeshConversion", "AssetRegistry" });
		}

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"RenderCore", "RHI", "MediaAssets", "AudioMixer", "ImageCore", "Json", "JsonUtilities",
		});

		// Windows draws the PDF pages in the sections panel.
		if (Target.Platform == UnrealTargetPlatform.Win64)
			PublicSystemLibraries.AddRange(new[] { "runtimeobject.lib", "shcore.lib", "shlwapi.lib" });
	}
}

