using UnrealBuildTool;

public class PianoViz : ModuleRules
{
	public PianoViz(ReadOnlyTargetRules Target) : base(Target)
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

