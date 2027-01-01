#pragma once

/** New versions of Vision, from the releases on GitHub. Each says its result as lines for the game. */
namespace Updates
{
void Hooks();
int Check(bool bPreview);
int Download(bool bPreview);
int Apply(bool bPreview, unsigned long Game);
}
