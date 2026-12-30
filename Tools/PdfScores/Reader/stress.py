"""Controlled rescan stress test, same split as the clean engraving."""
from corpus import root,ids,prepare
import cv2, pymupdf, numpy as np
import corpus
from pulse import refine
import bench

def stress():
    folder=root/'stress'
    folder.mkdir(exist_ok=True)
    rng=np.random.default_rng(20261230)
    for k,s in ids.items():
        if s!='validation': continue
        with pymupdf.open(root/f'{k}.pdf') as src,pymupdf.open() as doc:
            for p in src:
                pix=p.get_pixmap(dpi=145,colorspace=pymupdf.csGRAY)
                a=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
                h,w=a.shape
                a=cv2.warpAffine(a,cv2.getRotationMatrix2D((w/2,h/2),.55,1),(w,h),borderValue=255)
                a=np.clip(.78*a+31+np.linspace(-24,0,w)+rng.normal(0,8,a.shape),0,255).astype(np.uint8)
                stream=cv2.imencode('.jpg',a,[cv2.IMWRITE_JPEG_QUALITY,52])[1].tobytes()
                doc.new_page(width=p.rect.width,height=p.rect.height).insert_image(p.rect,stream=stream)
            doc.save(folder/f'{k}.pdf')
    corpus.root=folder
    prepare('validation')
    for k,s in ids.items():
        if s!='validation': continue
        refine(folder/str(k),folder/f'{k}_pulse')
        for f in (str(k),f'{k}_pulse'):
            print(bench.line(f,bench.compare(bench.load(root/f'{k}.mid'),bench.load(sorted((folder/f).glob('*.musicxml'))))[0]))

if __name__=='__main__':
    stress()
