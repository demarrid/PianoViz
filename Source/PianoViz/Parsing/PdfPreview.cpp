#include "Parsing/PdfPreview.h"

#include "Async/Async.h"
#include "ImageUtils.h"
#include "Misc/CoreMisc.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
THIRD_PARTY_INCLUDES_START
#include <roapi.h>
#include <shcore.h>
#include <shlwapi.h>
#include <wrl/client.h>
#include <wrl/wrappers/corewrappers.h>
#include <windows.data.pdf.h>
#include <windows.foundation.h>
#include <windows.storage.streams.h>
THIRD_PARTY_INCLUDES_END
#include "Windows/HideWindowsPlatformTypes.h"
#endif

TSharedRef<FPdfPreview, ESPMode::ThreadSafe> FPdfPreview::Open(const FString& Path, FOnCount OnCount, FOnPage OnPage)
{
	TSharedRef<FPdfPreview, ESPMode::ThreadSafe> Preview = MakeShared<FPdfPreview, ESPMode::ThreadSafe>();
	Preview->OnCount = MoveTemp(OnCount);
	Preview->OnPage = MoveTemp(OnPage);
	Async(EAsyncExecution::Thread, [Preview, Path]() { Preview->Run(Path); });
	return Preview;
}

void FPdfPreview::Send(TFunction<void(FPdfPreview&)> Work)
{
	AsyncTask(ENamedThreads::GameThread, [Self = AsShared(), Work = MoveTemp(Work)]()
	{
		if (!Self->bClosed) Work(*Self);
	});
}

#if PLATFORM_WINDOWS
namespace
{
using Microsoft::WRL::ComPtr;
using Microsoft::WRL::Wrappers::HStringReference;
namespace Pdf = ABI::Windows::Data::Pdf;
namespace Streams = ABI::Windows::Storage::Streams;

/** Wait for a Windows Runtime call on this worker thread. */
template <class T> bool Finish(const ComPtr<T>& Work)
{
	ComPtr<IAsyncInfo> Info;
	if (!Work || FAILED(Work.As(&Info))) return false;
	AsyncStatus Status = AsyncStatus::Started;
	while (SUCCEEDED(Info->get_Status(&Status)) && Status == AsyncStatus::Started) FPlatformProcess::Sleep(.001f);
	return Status == AsyncStatus::Completed;
}

ComPtr<Pdf::IPdfDocument> OpenPdf(const FString& Path)
{
	ComPtr<Streams::IRandomAccessStream> File;
	ComPtr<Pdf::IPdfDocumentStatics> Statics;
	ComPtr<__FIAsyncOperation_1_Windows__CData__CPdf__CPdfDocument> Loading;
	ComPtr<Pdf::IPdfDocument> Document;
	if (FAILED(CreateRandomAccessStreamOnFile(*Path, 0 /* read */, IID_PPV_ARGS(&File)))
		|| FAILED(RoGetActivationFactory(HStringReference(RuntimeClass_Windows_Data_Pdf_PdfDocument).Get(), IID_PPV_ARGS(&Statics)))
		|| FAILED(Statics->LoadFromStreamAsync(File.Get(), &Loading))
		|| !Finish(Loading) || FAILED(Loading->GetResults(&Document))) return nullptr;
	return Document;
}

bool DrawPage(Pdf::IPdfDocument& Document, int32 Page, int32 Width, FImage& Out)
{
	ComPtr<Pdf::IPdfPage> Sheet;
	ComPtr<IInspectable> Made;
	ComPtr<Pdf::IPdfPageRenderOptions> Options;
	ComPtr<Streams::IRandomAccessStream> Stream;
	ComPtr<ABI::Windows::Foundation::IAsyncAction> Drawing;
	ComPtr<IStream> Memory;
	Memory.Attach(SHCreateMemStream(nullptr, 0));
	if (!Memory || FAILED(Document.GetPage(Page - 1, &Sheet))
		|| FAILED(RoActivateInstance(HStringReference(RuntimeClass_Windows_Data_Pdf_PdfPageRenderOptions).Get(), &Made))
		|| FAILED(Made.As(&Options)) || FAILED(Options->put_DestinationWidth(Width))
		|| FAILED(CreateRandomAccessStreamOverStream(Memory.Get(), BSOS_DEFAULT, IID_PPV_ARGS(&Stream)))
		|| FAILED(Sheet->RenderWithOptionsToStreamAsync(Stream.Get(), Options.Get(), &Drawing))
		|| !Finish(Drawing)) return false;

	STATSTG Info = {};
	if (FAILED(Memory->Stat(&Info, STATFLAG_NONAME)) || Info.cbSize.QuadPart <= 0 || Info.cbSize.QuadPart > MAX_int32) return false;
	TArray<uint8> Png;
	Png.SetNumUninitialized((int32)Info.cbSize.QuadPart);
	ULONG Read = 0;
	if (FAILED(Memory->Seek({}, STREAM_SEEK_SET, nullptr)) || FAILED(Memory->Read(Png.GetData(), Png.Num(), &Read)) || Read != (ULONG)Png.Num()) return false;
	return FImageUtils::DecompressImage(Png.GetData(), Png.Num(), Out);
}
}

void FPdfPreview::Run(const FString& Path)
{
	const HRESULT Ready = RoInitialize(RO_INIT_MULTITHREADED);
	{
		const ComPtr<Pdf::IPdfDocument> Document = OpenPdf(Path);
		UINT32 Pages = 0;
		if (Document) Document->get_PageCount(&Pages);
		Send([Pages](FPdfPreview& Self) { Self.OnCount((int32)Pages); });
		const auto Draw = [&](int32 Page, bool bLarge)
		{
			TSharedRef<FImage> Image = MakeShared<FImage>();
			if (DrawPage(*Document.Get(), Page, bLarge ? LargeWidth : SmallWidth, *Image))
				Send([Page, bLarge, Image](FPdfPreview& Self) { Self.OnPage(Page, bLarge, *Image); });
			else
				UE_LOG(LogTemp, Warning, TEXT("Could not draw page %d of %s"), Page, *Path);
		};
		int32 Next = 1;
		// The owner closes this when it opens another file or goes away.
		while (Pages > 0 && !bClosed && !IsEngineExitRequested())
		{
			int32 Page = 0;
			if (Large.Dequeue(Page)) { if (Page >= 1 && Page <= (int32)Pages) Draw(Page, true); }
			else if (bDraw && Next <= (int32)Pages) Draw(Next++, false);
			else FPlatformProcess::Sleep(.02f);
		}
	}
	if (SUCCEEDED(Ready)) RoUninitialize();
}
#else
void FPdfPreview::Run(const FString& Path)
{
	Send([](FPdfPreview& Self) { Self.OnCount(0); });
}
#endif
