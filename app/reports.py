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
        from docx.shared import Inches, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        doc=Document()
        sec=doc.sections[0]
        sec.top_margin=Inches(.72);sec.bottom_margin=Inches(.7)
        sec.left_margin=Inches(.78);sec.right_margin=Inches(.78)
        normal=doc.styles["Normal"]
        normal.font.name="Malgun Gothic";normal.font.size=Pt(10);normal.font.color.rgb=RGBColor(43,54,70)
        normal._element.rPr.rFonts.set(qn("w:eastAsia"),"Malgun Gothic")
        normal.paragraph_format.space_after=Pt(7);normal.paragraph_format.line_spacing=1.3
        for style_name,size,color in [("Title",25,"172D4A"),("Heading 1",16,"246BFD"),("Heading 2",12,"246BFD")]:
            style=doc.styles[style_name];style.font.name="Malgun Gothic";style.font.size=Pt(size);style.font.bold=True;style.font.color.rgb=RGBColor.from_string(color);style._element.rPr.rFonts.set(qn("w:eastAsia"),"Malgun Gothic")
            style.paragraph_format.keep_with_next=True
        p=doc.add_paragraph(style="Subtitle");p.add_run(f.kind+" · "+r.baseMonth+" · "+r.dataType).font.color.rgb=RGBColor(90,108,132)
        doc.add_paragraph(r.title,style="Title")
        doc.add_heading("목차",level=1)
        toc=doc.add_paragraph()
        field=OxmlElement("w:fldSimple");field.set(qn("w:instr"),'TOC \\o "1-1" \\h \\z \\u');toc._p.addnext(field)
        doc.add_page_break()
        lines=body.splitlines()
        skip_prefixes=("공공기관 내부 보고서 ·","정책 검토 보고서 ·","통계 분석 보고서 ·","연구보고서 ·","경영진 요약보고서 ·","보도자료 ·","발표자료 ·","교통안전 교육과정 설계안 ·")
        for line in lines:
            text=line.strip()
            if not text or text.startswith(skip_prefixes) or text.startswith("목차\n"):continue
            if text in ("분석 개요","검토 배경","통계 개요","연구 요약","핵심 요약","핵심 내용","발표 요지","분석 목적","연구 목적","분석 대상 및 데이터","연구 대상 및 자료","주요 통계","정책 검토 지표","분석 지표","핵심 지표","세부 수치","발표 자료","분석 결과","주요 내용","후속 검토 사항","정책 대안 및 검토 사항","해석 시 유의점","후속 연구","결정 전 확인 사항","질의응답 준비","분석 한계","참고 사항","데이터 출처","교육 개요","주제 선정 근거","차시별 구성","교수설계안","강의 도입","평가문항","교육자료 및 사후 평가") or text.startswith("세부 근거 ·"):
                doc.add_heading(text,level=1)
            elif text.startswith("• "):
                doc.add_paragraph(text[2:],style="List Bullet")
            elif text[:1] in ("①","②","③","④") or text.startswith("정답"):
                doc.add_paragraph(text,style="List Bullet")
            else:
                p=doc.add_paragraph(text)
                p.paragraph_format.widow_control=True
        if image:
            p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.add_run().add_picture(image,width=Inches(6.1))
        for t in tables:
            table=doc.add_table(rows=0,cols=len(t[0]))
            table.style="Table Grid";table.alignment=WD_TABLE_ALIGNMENT.CENTER
            table.autofit=True
            for ridx,row in enumerate(t):
                cells=table.add_row().cells
                for cell,value in zip(cells,row):
                    cell.text=str(value);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    for p in cell.paragraphs:
                        p.paragraph_format.space_after=Pt(2)
                        for run in p.runs:
                            run.font.name="Malgun Gothic";run.font.size=Pt(8)
                            run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"),"Malgun Gothic")
                            if ridx==0:run.bold=True;run.font.color.rgb=RGBColor(255,255,255)
                    if ridx==0:
                        shade=OxmlElement("w:shd");shade.set(qn("w:fill"),"246BFD");cell._tc.get_or_add_tcPr().append(shade)
            if len(table.rows)>1:
                trPr=table.rows[0]._tr.get_or_add_trPr();repeat=OxmlElement("w:tblHeader");repeat.set(qn("w:val"),"true");trPr.append(repeat)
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
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER,TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table as PdfTable,TableStyle,Image as PdfImage,PageBreak,KeepTogether
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from xml.sax.saxutils import escape
        name="Korean"
        try:
            if font:pdfmetrics.registerFont(TTFont(name,font))
            else:pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"));name="HYSMyeongJo-Medium"
        except Exception:
            pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"));name="HYSMyeongJo-Medium"
        doc=SimpleDocTemplate(b,pagesize=A4,rightMargin=19*mm,leftMargin=19*mm,topMargin=18*mm,bottomMargin=18*mm,title=r.title,author="MOVE INSIGHT")
        styles=getSampleStyleSheet()
        titleStyle=ParagraphStyle("ReportTitle",parent=styles["Title"],fontName=name,fontSize=23,leading=31,textColor=colors.HexColor("#172D4A"),alignment=TA_LEFT,spaceAfter=13)
        headStyle=ParagraphStyle("ReportHeading",parent=styles["Heading2"],fontName=name,fontSize=13,leading=19,textColor=colors.HexColor("#246BFD"),spaceBefore=15,spaceAfter=6,keepWithNext=True)
        bodyStyle=ParagraphStyle("ReportBody",parent=styles["BodyText"],fontName=name,fontSize=9.5,leading=15,textColor=colors.HexColor("#2B3646"),spaceAfter=6,wordWrap="CJK")
        smallStyle=ParagraphStyle("ReportMeta",parent=bodyStyle,fontSize=8,textColor=colors.HexColor("#62728A"))
        story=[Paragraph(escape(f.kind)+" · "+escape(r.baseMonth)+" · "+escape(r.dataType),smallStyle),Spacer(1,4*mm),Paragraph(escape(r.title),titleStyle),Paragraph("목차",headStyle)]
        headings=[]
        known=("분석 개요","검토 배경","통계 개요","연구 요약","핵심 요약","핵심 내용","발표 요지","분석 목적","연구 목적","분석 대상 및 데이터","연구 대상 및 자료","주요 통계","정책 검토 지표","분석 지표","핵심 지표","세부 수치","발표 자료","분석 결과","주요 내용","후속 검토 사항","정책 대안 및 검토 사항","해석 시 유의점","후속 연구","결정 전 확인 사항","질의응답 준비","분석 한계","참고 사항","데이터 출처","교육 개요","주제 선정 근거","차시별 구성","교수설계안","강의 도입","평가문항","교육자료 및 사후 평가")
        content=[]
        skip_prefixes=("공공기관 내부 보고서 ·","정책 검토 보고서 ·","통계 분석 보고서 ·","연구보고서 ·","경영진 요약보고서 ·","보도자료 ·","발표자료 ·","교통안전 교육과정 설계안 ·")
        for raw in body.splitlines():
            text=raw.strip()
            if not text or text.startswith(skip_prefixes) or text.startswith("목차"):continue
            if text in known or text.startswith("세부 근거 ·"):headings.append(text);content.append((text,"heading"))
            elif text.startswith("• "):content.append(("• "+escape(text[2:]),"body"))
            else:content.append((escape(text), "body"))
        tocdata=[[Paragraph(escape(x),smallStyle)] for x in headings]
        if tocdata:
            toc=PdfTable(tocdata,colWidths=[doc.width],hAlign="LEFT")
            toc.setStyle(TableStyle([("LEFTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),("LINEBELOW",(0,0),(-1,-1),.3,colors.HexColor("#E3E9F1"))]))
            story.extend([toc,PageBreak()])
        for text,kind in content:
            if kind=="heading":story.append(Paragraph(escape(text),headStyle))
            else:story.append(Paragraph(text,bodyStyle))
        if image:
            image.seek(0);story.extend([Spacer(1,5*mm),PdfImage(image,width=160*mm,height=100*mm,kind="proportional")])
        for t in tables:
            if not t:continue
            data=[[Paragraph(escape(str(v)),smallStyle) for v in row] for row in t[:101]]
            if len(t)>101: data.append([Paragraph("나머지 자료는 XLSX 파일에서 확인할 수 있습니다.",smallStyle)]+[""]*(len(t[0])-1))
            table=PdfTable(data,repeatRows=1,hAlign="LEFT")
            table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#246BFD")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D7DFEA")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("FONTSIZE",(0,0),(-1,-1),7),("LEFTPADDING",(0,0),(-1,-1),5),("RIGHTPADDING",(0,0),(-1,-1),5),("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
            story.extend([Spacer(1,4*mm),table])
        def page(canvas,document):
            canvas.saveState();canvas.setStrokeColor(colors.HexColor("#E3E9F1"));canvas.line(19*mm,14*mm,A4[0]-19*mm,14*mm);canvas.setFont(name,8);canvas.setFillColor(colors.HexColor("#62728A"));canvas.drawString(19*mm,9*mm,"MOVE INSIGHT · "+r.baseMonth);canvas.drawRightString(A4[0]-19*mm,9*mm,str(document.page));canvas.restoreState()
        doc.build(story,onFirstPage=page,onLaterPages=page)
    return Response(b.getvalue(),media_type="application/octet-stream",headers={"Content-Disposition":f'attachment; filename="move.{f.format}"'})
