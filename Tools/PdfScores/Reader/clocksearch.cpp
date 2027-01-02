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

// Debug-only n-best entry point. Output arrays have K*n elements; one result
// count is returned. Report counters have a fixed eight-element layout.
extern "C" CLOCK_EXPORT int clock_decode_nbest(int n, const double* x, const int* staff, const int* stem,
    const int* slot, const int* group, const double* skip, const int* first, const int64_t* ticks, const int* ratio,
    const double* value, const double* tuplet, const float* onset, const int* known, const int64_t* likely,
    int64_t length, double space, const double* cost, int beam, int k, int maxOffers, int64_t* on, int* choice,
    double* scores, double* optical, int64_t* stats)
{
    if(n<1 || n>512 || k<1 || k>5 || beam<1 || beam>1024 || maxOffers<1) return -1;
    std::vector<ClockSearch::FEvent> events(n);
    for (int i=0;i<n;++i)
    {
        auto& e=events[i];
        e.X=x[i];e.Staff=staff[i];e.Stem=stem[i];e.Slot=slot[i];e.Group=group[i];e.Skip=skip[i];
        for(int j=first[i];j<first[i+1];++j)e.Options.push_back({ticks[j],ratio[j],value[j],tuplet[j]});
        e.Onset=known[i]?onset+size_t(i)*ClockSearch::OnsetBins:nullptr;
        for(int j=0;j<3;++j)e.Likely[j]=likely[i*3+j];
    }
    ClockSearch::FCosts c;
    double* fields=reinterpret_cast<double*>(&c);
    for(size_t j=0;j<sizeof(c)/sizeof(double);++j)fields[j]=cost[j];
    ClockSearch::FSearchReport report;
    ClockSearch::Decode(events,length,space,c,size_t(beam),size_t(k),&report,size_t(maxOffers));
    for(size_t j=0;j<report.Paths.size();++j)
    {
        scores[j]=report.Paths[j].Cost;optical[j]=report.Paths[j].Optical;
        for(int i=0;i<n;++i){on[j*n+i]=report.Paths[j].On[i];choice[j*n+i]=report.Paths[j].Choice[i];}
    }
    stats[0]=report.Offers;stats[1]=report.StateMerges;stats[2]=report.HistoryMerges;
    stats[3]=report.HistoryPruned;stats[4]=report.StatePruned;stats[5]=report.PeakNodes;
    stats[6]=int64_t(report.Truncated) | (int64_t(report.WorkLimitHit)<<1) | (int64_t(report.InvalidLimit)<<2);stats[7]=report.Paths.size();
    return int(report.Paths.size());
}
