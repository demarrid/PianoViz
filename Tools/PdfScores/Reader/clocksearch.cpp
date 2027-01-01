// C interface for the experiments. The app includes ClockSearch.h directly.
#include "ClockSearch.h"

#ifdef _WIN32
#define CLOCK_EXPORT __declspec(dllexport)
#else
#define CLOCK_EXPORT __attribute__((visibility("default")))
#endif

extern "C" CLOCK_EXPORT double clock_decode(int n, const double* x, const int* staff, const int* stem,
	const int* slot, const int* group, const double* skip, const int* first, const int64_t* ticks, const int* ratio,
	const double* value, const double* tuplet, const float* onset, const int* known, const int64_t* likely,
	int64_t length, double space, const double* cost, int beam, int64_t* on, int* choice)
{
	std::vector<ClockSearch::FEvent> events(n);
	for (int i = 0; i < n; ++i)
	{
		auto& e = events[i];
		e.X = x[i]; e.Staff = staff[i]; e.Stem = stem[i]; e.Slot = slot[i]; e.Group = group[i]; e.Skip = skip[i];
		for (int k = first[i]; k < first[i + 1]; ++k) e.Options.push_back({ticks[k], ratio[k], value[k], tuplet[k]});
		e.Onset = known[i] ? onset + size_t(i) * ClockSearch::OnsetBins : nullptr;
		for (int k = 0; k < 3; ++k) e.Likely[k] = likely[i * 3 + k];
	}
	ClockSearch::FCosts c;
	double* fields = reinterpret_cast<double*>(&c);
	for (size_t k = 0; k < sizeof(c) / sizeof(double); ++k) fields[k] = cost[k];
	const double result = ClockSearch::Decode(events, length, space, c, size_t(beam));
	for (int i = 0; i < n; ++i) { on[i] = events[i].On; choice[i] = events[i].Choice; }
	return result;
}
