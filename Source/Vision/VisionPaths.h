#pragma once

#include "CoreMinimal.h"

/**
 * Every place on disk that Vision reads or writes. Nothing else asks the engine for a folder.
 *
 *   App      files that come with Vision. Read only: an update replaces them.
 *   Data     what the player made, and readings of their PDFs. No update, repair or uninstall touches it.
 *   Extras   optional downloads, which can be removed and fetched again.
 *   Private  the maintainer's own experiments. It exists only in a build made with VISION_PRIVATE.
 *
 * In a developer run these are the project folder, its Saved folder, and Tools with Saved/Omr, as before.
 * An installed Vision keeps its data in %LOCALAPPDATA%\Vision, away from the folder of the program itself.
 */
namespace VisionPaths
{
	/** The maintainer's experiments with recordings of pianists. They are off unless Vision.Build.cs finds them switched on, and never in a packaged game. */
	inline constexpr bool bExperiments = VISION_PRIVATE != 0;

	/** True for the packaged game, false when the editor target runs the project. */
	bool IsInstalled();

	FString App(const TCHAR* Relative);
	FString Content(const TCHAR* Relative);
	FString Data(const TCHAR* Relative);
	FString Extras(const TCHAR* Relative);
	/** A file of the private folder, or nothing in a public build or when the file is not there. */
	FString Private(const TCHAR* Relative);

	/** The sound program, its plug-in and its samples. */
	FString PianoHost();
	/** The small program that starts the game, looks for updates and fetches the extras. Missing in most developer runs. */
	FString Launcher();

	/** The Python of the accurate PDF reader, or nothing when it is not installed. */
	FString ReaderPython();
	FString Audiveris();
	/** The Python and the decoder that line a recording up with the notes, or nothing. */
	FString MatcherPython();
	FString FFmpeg();

	/** Lets the scripts that Vision starts find the same folders. Called once when the game begins. */
	void TellScripts();

	/** "1.0.0", from ProjectVersion in Config/DefaultGame.ini or DefaultEngine.ini. The only place the number is written. */
	FString Version();

	/** Copies the Vision folder of a developer's Saved folder into the data of an installed Vision. Keeps what is already there. Returns the number of files, or -1. */
	int32 ImportDeveloperData(const FString& SavedFolder);
}
