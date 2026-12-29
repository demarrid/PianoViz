#pragma once

#include "CoreMinimal.h"

/**
 * A clock whose speed changes at known points: To rises by Rate for every unit of From.
 * Both directions stay exact across a change, so audio and picture can use either.
 */
struct FRollClock
{
	struct FPoint { double From, To, Rate; };
	TArray<FPoint> Points;

	void Reset(double From, double To, double Rate) { Points = {{From, To, Rate}}; }

	double At(double From) const
	{
		if (Points.IsEmpty()) return 0;
		int32 i = Points.Num() - 1;
		while (i > 0 && Points[i].From > From) --i;
		return Points[i].To + (From - Points[i].From) * Points[i].Rate;
	}

	double Inverse(double To) const
	{
		if (Points.IsEmpty()) return 0;
		int32 i = Points.Num() - 1;
		while (i > 0 && Points[i].To > To) --i;
		return Points[i].From + (To - Points[i].To) / Points[i].Rate;
	}

	/** Change speed when To reaches a value. Replaces any change planned after it. */
	void SetRate(double AtTo, double Rate)
	{
		const double From = Inverse(AtTo);
		while (Points.Num() > 0 && Points.Last().To >= AtTo) Points.Pop();
		Points.Add({From, AtTo, Rate});
	}
};
