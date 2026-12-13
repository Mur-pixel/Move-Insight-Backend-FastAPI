from typing import Literal
import csv,io,textwrap
from pathlib import Path
from pydantic import BaseModel,Field
from fastapi.responses import Response
from .models import Result


class Report(BaseModel):
    result:Result
    kind:str="통계 분석 보고서"
    body:str=Field("",max_length=50000)
    chart:bool=False
    format:Literal["docx","xlsx","pptx","pdf","txt","csv"]="docx"


def conditions(r):
    labels={"region":"지역","job":"업종","career":"경력","age":"연령","minimum":"최소 연령","cost":"1인당 교육비(원)","participation":"참여율(%)","budget":"가용 예산(원)","entry":"연간 유입","retirement":"연간 은퇴율(%)","x":"독립변수","y":"종속변수","method":"분석 방법","controls":"통제변수","group":"분류","metric":"지표","regions":"비교 지역"}
    hide={"entry","retirement"} if "안전교육 예산" in r.title else {"minimum","budget","participation","cost"}
    return " · ".join(f"{labels[k]} {v}" for k,v in r.filters.items() if k in labels and k not in hide and v!="전체" and v!=[])


def generate(f:Report)->dict[str,str]:
    r=f.result
    items=["핵심 요약","주요 수치","검토 사항","한계와 출처"]
    if "정책" in f.kind:items[2]="정책 대안 및 검토 사항"
    if "연구" in f.kind:items[1]="연구 설계와 통계량"
    parts=[f.kind,r.title,"목차 · "+" / ".join(items),items[0],r.summary,items[1],
           conditions(r),
           "\n".join(f"{k}   {v:,}" if isinstance(v,(int,float)) else f"{k}   {v}" for k,v in r.metrics.items()),
           items[2],*r.insights,items[3],*r.limitations,*r.sources]
    return {"body":"\n\n".join(parts)}


def safe(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v


def export(f:Report):
    r=f.result
    b=io.BytesIO()
    body=(f.body or r.summary)+"\n\n자료 · "+" / ".join(r.sources)
    tables=[]
    for rows in r.tables:
        if not rows:continue
        keys=list(dict.fromkeys(k for row in rows for k in row))
        tables.append([keys]+[[safe(row.get(k,"")) for k in keys] for row in rows])
    image=None
    font=next((str(p) for p in map(Path,["C:/Windows/Fonts/malgun.ttf","/System/Library/Fonts/Supplemental/AppleGothic.ttf","/usr/share/fonts/truetype/nanum/NanumGothic.ttf"]) if p.exists()),None)
    if f.chart and tables:
        from PIL import Image,ImageDraw,ImageFont
        data=tables[0][1:18]
        labels=[(str(a[0]),float(a[1])) for a in data if len(a)>1 and isinstance(a[1],(int,float))]
        if labels:
            im=Image.new("RGB",(1050,60+len(labels)*38),"white")
            draw=ImageDraw.Draw(im)
            face=ImageFont.truetype(font,22) if font else ImageFont.load_default()
            draw.text((15,5),str(tables[0][0][1]),font=face,fill="#102A43")
            for i,(key,v) in enumerate(labels):
                y=48+38*i
                w=600*abs(v)/(max(abs(x[1]) for x in labels) or 1)
                draw.text((10,y),key[:12],font=face,fill="#102A43")
                draw.rectangle((220,y,220+w,y+24),fill="#246BFD" if v>=0 else "#16B8A6")
                draw.text((230+w,y),f"{v:,.4g}",font=face,fill="#102A43")
            image=io.BytesIO()
            im.save(image,"PNG")
            image.seek(0)
    if f.format=="txt":b.write(body.encode("utf-8-sig"))
    elif f.format=="csv":
        out=io.StringIO()
        writer=csv.writer(out)
        for t in tables:writer.writerows(t);writer.writerow([])
        b.write(out.getvalue().encode("utf-8-sig"))
    elif f.format=="xlsx":
        from openpyxl import Workbook
        from openpyxl.drawing.image import Image as SheetImage
        book=Workbook()
        book.active.title="요약"
        for line in body.splitlines():book.active.append([safe(line)])
        book.active.column_dimensions["A"].width=100
        for idx,t in enumerate(tables):
            sheet=book.create_sheet(f"분석 {idx+1}")
            for row in t:sheet.append(row)
            sheet.freeze_panes="B2"
            for col in sheet.columns:sheet.column_dimensions[col[0].column_letter].width=21
        if image:book.create_sheet("차트").add_image(SheetImage(image),"A1")
        book.save(b)
    elif f.format=="docx":
        from docx import Document
        from docx.shared import Inches
        doc=Document()
        doc.add_heading(r.title,0)
        for line in body.splitlines():
            if line:doc.add_paragraph(line)
        if image:doc.add_picture(image,width=Inches(6))
        for t in tables:
            table=doc.add_table(rows=0,cols=len(t[0]))
            table.style="Light Shading Accent 1"
            for row in t:
                for cell,value in zip(table.add_row().cells,row):cell.text=str(value)
        doc.save(b)
    elif f.format=="pptx":
        from pptx import Presentation
        from pptx.util import Pt, Inches
        deck=Presentation()
        lines=[v for line in body.splitlines() for v in textwrap.wrap(line,36)]
        for start in range(0,len(lines),10):
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text=r.title[:42]
            slide.shapes.title.text_frame.paragraphs[0].font.size=Pt(26)
            box=slide.placeholders[1]
            box.text="\n".join(lines[start:start+10])
            for para in box.text_frame.paragraphs:para.font.size=Pt(16)
        if image:deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(image,Inches(.5),Inches(.5),width=Inches(9))
        deck.save(b)
    else:
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.lib.utils import ImageReader
        name="Korean" if font else "HYSMyeongJo-Medium"
        pdfmetrics.registerFont(TTFont(name,font) if font else UnicodeCIDFont(name))
        pdf=Canvas(b,pagesize=(595,842))
        y=785
        for i,line in enumerate([r.title,*body.splitlines()]):
            for part in textwrap.wrap(line,28 if not i else 44) or [""]:
                if y<55:pdf.showPage();y=785
                pdf.setFont(name,17 if not i else 10)
                pdf.drawString(50,y,part)
                y-=24 if not i else 16
        if image:
            pdf.showPage()
            pdf.drawImage(ImageReader(image),45,390,width=505,height=360,preserveAspectRatio=True)
        pdf.save()
    return Response(b.getvalue(),media_type="application/octet-stream",headers={"Content-Disposition":f'attachment; filename="move.{f.format}"'})