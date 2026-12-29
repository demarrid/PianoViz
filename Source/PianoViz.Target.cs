using UnrealBuildTool;

public class PianoVizTarget : TargetRules
{
	public PianoVizTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("PianoViz");
	}
}
