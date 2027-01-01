#pragma once
#include <string>
#include <vector>

/** The optional downloads listed in Extras.txt. The game shows them in Settings and starts this program to fetch or remove one. */
namespace Extras
{
struct FPlaces { std::string List, Into, Home, App; };

/** Fetches, checks and installs one. Says "progress <percent> <words>", then "done" or "error <words>". Running it again carries on. */
int Get(const std::string& Id, const FPlaces& Places);
int Remove(const std::string& Id, const FPlaces& Places);
}
