#pragma once

#include "CoreMinimal.h"

// Dimensions fitted to the photographed keyboard, in scene units.
// The shoulder cut is wider than the ebony itself.
namespace PianoProfile
{
constexpr float Pitch = 23.5f;
constexpr float Gap = 1.4f;
constexpr float Socket = 14.85f;
constexpr float Base = 10.25f;
constexpr float Crown = 9.48f;
constexpr float Rise = 13.f;
constexpr float ShoulderClearance = 1.6f;

inline float Offset(int Note)
{
	if (Note == 22) return 0.f;
	switch (Note % 12)
	{
	case 1: return -2.37f;
	case 3: return  2.37f;
	case 6: return -3.17f;
	case 10: return 3.17f;
	default: return 0.f;
	}
}

inline int Shape(int Note)
{
	return Note == 21 || Note == 23 || Note == 108 ? Note : Note % 12;
}

inline FVector2D Tail(int Note)
{
	const int Id = Shape(Note);
	const double Half = (Pitch-Gap)*.5;
	const double Inner = (Pitch-Socket)*.5;
	const bool Left = Id == 2 || Id == 4 || Id == 7 || Id == 9 || Id == 11 || Id == 23;
	const bool Right = Id == 0 || Id == 2 || Id == 5 || Id == 7 || Id == 9 || Id == 21;
	return FVector2D(Left ? -Inner + Offset(Note-1) : -Half,
	                 Right ? Inner + Offset(Note+1) : Half);
}
}
