"""Write a paginated vector PDF from the systems laid out by Vision."""
import argparse
from pathlib import Path

import pymupdf as pdf
from engrave_view import ROOT, parse

FONTS = ROOT/'Content/Fonts'
SERIF = FONTS/'SourceSerif4-Regular.ttf'
FACES = ['tiro', 'tiit', 'tibo', 'SourceSerif', 'SourceSemi']


def draw(page, system, x0, top, space, numbers):
    """All positions, sizes, text and line breaks come from the game's item stream."""
    line = page.new_shape()
    y0 = top-space*system['top']
    for i in system['items']:
        k = i['kind']
        x, y = x0+i['x']*space, y0+i['y']*space
        r, b = x0+i['x2']*space, y0+i['y2']*space
        size = i['size']*space
        if k == 0:
            line.insert_text((x,y), chr(i['code']), fontname='Bravura', fontsize=4*size)
        elif k == 1:
            line.draw_line((x,y), (r,b))
            line.finish(width=size)
        elif k == 2:
            h = size/2
            line.draw_polyline([(x,y-h),(r,b-h),(r,b+h),(x,y+h)])
            line.finish(color=None, fill=(0,))
        elif k in (3,6):
            c = .14 if k == 6 else .25
            lift = size if k == 6 else size*max(.8,min(1.7,(r-x)/space*.12))
            other = i['size2']*space if k == 6 else lift
            t = (.145 if k == 6 else .11)*space
            a = (x+c*(r-x), y+c*(b-y)+lift)
            z = (r-c*(r-x), b-c*(b-y)+other)
            line.draw_bezier((x,y),(a[0],a[1]-t),(z[0],z[1]-t),(r,b))
            line.draw_bezier((r,b),(z[0],z[1]+t),(a[0],a[1]+t),(x,y))
            line.finish(color=None, fill=(0,))
        elif k == 4:
            while x < r:
                line.draw_line((x,y),(min(x+.55*space,r),y))
                x += space
            line.finish(width=size)
        elif k == 5 and numbers:
            line.insert_text((x,y+space),str(i['code']),fontname='SourceSerif',fontsize=1.22*space,color=(.28,))
        elif k == 7:
            count = max(1,round((b-y)/(.98*space)))
            h = (b-y)/count
            x -= .14*space
            for j in range(count):
                v = y+j*h
                for w in (-.09,0,.09):
                    line.draw_bezier((x,v),(x+(.84+w)*space,v+.34*h),
                                     (x+(-.41+w)*space,v+.58*h),(x,v+h))
                    line.finish(width=.115*space,closePath=False)
        elif k == 8:
            line.insert_text((x,y),i['text'],fontname=FACES[i['style']],fontsize=size)
    line.commit()


def export(sheet, output, paper='a4', numbers=True, title=''):
    raw = sheet.read_bytes()
    systems = parse(raw.decode('utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig'))
    if not systems:
        raise ValueError('No engraved systems in this sheet')
    width,height = pdf.paper_size(paper)
    doc = pdf.open()
    doc.set_metadata({'title': title or output.stem, 'creator':'Vision'})
    space = (width-60)/(max(z['width'] for z in systems)+3)
    faces = [pdf.Font(fontname=k) for k in FACES[:3]] + [
        pdf.Font(fontfile=str(path)) for path in (SERIF,FONTS/'SourceSerif4-Semibold.ttf')]
    y = height
    for z in systems:
        left, right = -1., z['width']+2
        for i in z['items']:
            left = min(left, i['x']-1)
            reach = (faces[i['style']].text_length(i['text'],fontsize=i['size'])
                     if i['kind']==8 else 3.)
            right = max(right, i['x']+reach, i['x2'])
        scale = min(space,(width-60)/(right-left),(height-100)/max(1,z['bottom']-z['top']))
        extent = (z['bottom']-z['top'])*scale
        if y+extent > height-36:
            page = doc.new_page(width=width,height=height)
            for key,path in [('Bravura',FONTS/'Bravura.otf'),('SourceSerif',SERIF),('SourceSemi',FONTS/'SourceSerif4-Semibold.ttf')]:
                page.insert_font(fontname=key,fontfile=str(path))
            page.insert_text((width-40,height-18),str(len(doc)),fontname='SourceSerif',fontsize=9)
            y = 32
            if len(doc)==1 and title:
                page.insert_text((30,36),title,fontname='SourceSemi',fontsize=17)
                y = 57
        draw(page,z,30-left*scale,y,scale,numbers)
        y += extent+4.5*scale
    # Keep glyph IDs for the music font, including the private-use symbols.
    doc.save(str(output),garbage=4,deflate=True)
    doc.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sheet',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--paper',choices=['a4','letter'],default='a4')
    ap.add_argument('--no-numbers',action='store_true')
    ap.add_argument('--title',default='')
    ap.add_argument('--consume',action='store_true',help='Remove a temporary .items file after export')
    args = ap.parse_args()
    export(args.sheet,args.output,args.paper,not args.no_numbers,args.title)
    if args.consume and args.sheet.suffix == '.items':
        args.sheet.unlink()
