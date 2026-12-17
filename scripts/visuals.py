"""ASTRA split-screen compositor. All numeric values use the current frame or audio."""
import math
import os
from pathlib import Path
from functools import lru_cache
import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from topology import EDGES

W,H = 1920,900
LW,TOP = 960,66
AA = cv.LINE_AA
WHITE, ICE, BLUE = '#f1f7fb', '#69e6ff', '#44c9fc'
MUTED, DIM, GOLD = '#a4bccd', '#7493aa', '#fab95e'
FONTDIR = Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
MP = np.array(EDGES, dtype=np.int32)
KEYS = np.unique(MP)
CURVES = [[33,160,158,133,153,144,33],[362,385,387,263,373,380,362],
          [70,105,107],[336,334,300],[61,37,0,267,291,321,314,17,84,91,61],
          [78,13,308,14,78],[168,6,4,1,2],[98,2,327],[10,109,67,103,162,127,234,93,132,172,150,176,152,400,379,397,361,323,454,356,389,332,297,338,10]]


def bgr(code):
    return tuple(bytes.fromhex(code[1:])[::-1])


@lru_cache(128)
def font(size, style="c"):
    files = {"c":"msjhbd.ttc","reg":"msjh.ttc","num":"segoeuib.ttf","mono":"consola.ttf","bold":"consolab.ttf"}
    paths = [FONTDIR/files[style]]
    if style in ("c","reg"):
        paths += [FONTDIR/"msyh.ttc", Path("/System/Library/Fonts/PingFang.ttc"),
                  Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")]
    else:
        paths += [Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
                  Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
    for file in paths:
        if file.is_file():
            return ImageFont.truetype(str(file),size)
    raise ValueError("請安裝微軟正黑體或 Noto Sans CJK 後再製作影片。")


def text(draw, x, y, s, size=24, ink=WHITE, style='c', anchor='lm', width=0):
    f = font(size,style)
    while width and f.getlength(s)>width and size>12:
        size -= 1
        f = font(size,style)
    draw.text((x,y),s,font=f,fill=ink,anchor=anchor)


@lru_cache(1200)
def patch(s,size,color,style):
    f=font(size,style)
    l,t,r,b=f.getbbox(s)
    layer=Image.new('L',(max(1,r-l+4),max(1,b-t+4)))
    ImageDraw.Draw(layer).text((2-l,2-t),s,font=f,fill=255)
    a=np.asarray(layer)
    return cv.merge([a]*3),bgr(color)


def dynamic(im, s,x,y,size=22,color=WHITE,style="bold",right=False):
    a,c=patch(s,size,color,style)
    h,w=a.shape[:2]
    x=x-w if right else x
    roi=im[y-h//2:y-h//2+h,x:x+w]
    if roi.shape==a.shape:
        roi[:]=cv.add(cv.multiply(roi,cv.bitwise_not(a),scale=1/255),
                      cv.multiply(a,(*c,0),scale=1/255))


def clock(t):
    mins,s=divmod(int(t),60)
    return f"{mins:02}:{s:02}"


def base(title, local):
    img=Image.new("RGB",(W,H),'#091929')
    d=ImageDraw.Draw(img)
    d.rectangle((0,0,W,TOP),'#05111e')
    for x in range(LW,W,42):
        d.line((x,TOP,x,H),fill='#102235')
    for y in range(TOP,H,42):
        d.line((LW,y,W,y),fill='#102235')
    d.rectangle((0,0,7,65),fill=ICE)
    text(d,33,31,'ASTRA',30,WHITE,'num')
    text(d,144,34,'/   FACE LAB',21,ICE,'bold')
    d.line((316,16,316,49),fill='#2a4357',width=2)
    d.ellipse((344,27,355,38),fill='#ff726d')
    text(d,372,32,title,24,WHITE,width=552)
    if not local:
        text(d,997,32,'臉部動作與聲音分析',25,WHITE)
        text(d,1270,34,'FACE   /   AUDIO',19,DIM,'bold')
    d.line((960,65,1919,65),fill='#28475a',width=2)
    d.rounded_rectangle((995,94,1435,278),radius=14,fill='#0b2b40',outline='#2d9fbb',width=2)
    text(d,1020,128,'嘴部開合度',26,ICE)
    text(d,1410,129,'MOUTH',19,MUTED,'bold',anchor='rm')
    text(d,1409,209,'內唇間距 ÷ 嘴寬',21,MUTED,'reg','rm')
    d.rounded_rectangle((1021,251,1409,257),3,fill='#1a495f')
    for j,(label,unit) in enumerate([('眼高寬比','%'),('頭部側傾','°'),('音訊電平','dBFS')]):
        y=326+j*56
        text(d,1000,y,label,25,WHITE)
        d.rounded_rectangle((1137,y-5,1300,y+5),5,fill='#1d394f')
        if j==2:
            text(d,1433,y,'dBFS',17,MUTED,'mono','rm')
    cx,cy=1674,281
    for rr,clr in [(192,'#183952'),(177,'#153448'),(129,'#112c41')]:
        d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),outline=clr)
    for angle in range(0,360,3):
        rad=math.radians(angle)
        a,b=math.cos(rad),math.sin(rad)
        leng=9 if angle%30==0 else 3
        d.line((cx+182*a,cy+182*b,cx+(182+leng)*a,cy+(182+leng)*b),fill='#38677c',width=2)
    for dy in [-51,0,51]:
        d.line((cx-154,cy+dy,cx+154,cy+dy),fill='#153244')
    for dx in [-51,0,51]:
        d.line((cx+dx,cy-154,cx+dx,cy+154),fill='#153244')
    d.rounded_rectangle((995,487,1882,692),radius=14,fill='#0f2538',outline='#214358',width=2)
    for yy in (555,623):
        d.line((1017,yy,1861,yy),fill='#254359')
    for y,label,color in [(521,'表情',ICE),(589,'發言',GOLD),(657,'查證' if local else '判讀','#99ebca')]:
        d.rounded_rectangle((1016,y-21,1097,y+21),7,fill={ICE:'#17374a',GOLD:'#393131'}.get(color,'#143b39'))
        text(d,1056,y-1,label,23,color,'c','mm')
    text(d,998,714,'原音波形',23,WHITE)
    text(d,1117,715,'AUDIO WAVEFORM',18,DIM,'bold')
    text(d,1876,715,'6 SEC',18,MUTED,'mono','rm')
    d.rounded_rectangle((995,740,1882,840),9,fill='#061320',outline='#17364a')
    d.line((1012,790,1862,790),fill='#235066')
    for x in range(1013,1864,142):
        d.line((x,750,x,830),fill='#112a3e')
    d.ellipse((999,866,1009,876),fill=ICE)
    text(d,1021,871,'外觀分類無法確認內心情緒，也無法推算說謊機率。',19,MUTED,'reg')
    text(d,1878,871,'MEDIAPIPE' if local else 'GEMINI  +  MEDIAPIPE',18,DIM,'bold','rm')
    return cv.cvtColor(np.asarray(img),cv.COLOR_RGB2BGR)


def boxline(im, points, scale):
    x,y=np.min(points,axis=0).astype(int)
    a,b=np.max(points,axis=0).astype(int)
    h,w=im.shape[:2]
    x,y,a,b=max(8,x-scale),max(8,y-scale),min(w-9,a+scale),min(h-9,b+scale)
    if a-x<35 or b-y<35:
        return
    arm=max(18,min(37,int((a-x)*.15)))
    for i,dx in [(x,arm),(a,-arm)]:
        for j,dy in [(y,arm),(b,-arm)]:
            p=np.int32([[i+dx,j],[i,j],[i,j+dy]])
            cv.polylines(im,[p],False,(56,72,9),6,AA)
            cv.polylines(im,[p],False,bgr(ICE),3,AA)


def mesh(im, points, big):
    p=points.round().astype(np.int32)
    cv.polylines(im,p[MP],False,(137,107,35) if big else (255,206,76),1,AA)
    cv.polylines(im,[p[indices] for indices in CURVES],False,(240,210,99) if big else (248,244,140),1,AA)
    for x,y in p[KEYS]:
        cv.circle(im,(x,y),2 if big else 2,(255,247,188),-1,AA)
    for idx in [468,473]:
        cv.circle(im,p[idx],3,(252,253,227),-1,AA)


def metrics(q):
    def distance(a,b):
        return np.linalg.norm(q[a]-q[b])
    mouth=100*distance(13,14)/max(1,distance(61,291))
    eyes=50*(distance(159,145)/max(1,distance(33,133))+distance(386,374)/max(1,distance(362,263)))
    axis=q[263]-q[33]
    roll=abs(math.degrees(math.atan2(axis[1],axis[0])))
    return mouth,eyes,roll


def split_lines(s, max_width, size):
    font_obj=font(size)
    lines=[]
    for line in s.splitlines():
        if font_obj.getlength(line)>max_width:
            mid=len(line)//2
            choices=[i+1 for i,ch in enumerate(line) if ch in "，。？、" and abs(i-mid)<=6]
            k=min(choices,key=lambda n:abs(n-mid)) if choices else mid
            lines.extend((line[:k],line[k:]))
        else:
            lines.append(line)
    return lines


class Dashboard:
    def __init__(self,audio,total,title="影片分析",local=False):
        self.background=base(title,local)
        self.total=total
        self.last=None
        self.signal=None
        self.wave=None
        if len(audio):
            n=len(audio)//400
            block=audio[:400*n].reshape(n,400).astype(np.float32)/32768.0
            power=np.mean(block*block,axis=1)
            self.signal=10*np.log10(1e-10+np.convolve(power,np.ones(6)/6,mode="same"))
            self.wave=np.clip((np.sqrt(power)*5.0)**.65,0,1)
        self.fade=np.tile(np.linspace(1,.08,230,dtype=np.float32)[:,None,None],(1,LW,3))
        self.absent=Image.new("RGB",(355,75),'#0a1c2e')
        d=ImageDraw.Draw(self.absent)
        text(d,177,20,"暫停臉部量測",25,MUTED,"c","mm")
        text(d,177,55,"NO STABLE LANDMARKS",16,DIM,"bold","mm")
        self.absent=cv.cvtColor(np.array(self.absent),cv.COLOR_RGB2BGR)

    def words(self,row):
        token=tuple(row.get(k,'') for k in ('speaker','face','context','caption','check','tag',
                                            'kind','claim','verdict','refs','qid'))
        if token==self.last:
            return
        self.last=token
        speaker,face,context,caption,check,tag,kind,claim,verdict,refs,qid=token
        if tag:
            top=Image.new('RGB',(625,60),'#05111e')
            text(ImageDraw.Draw(top),1,29,tag,26,ICE,'c',width=616)
            self.background[3:63,997:1622]=cv.cvtColor(np.asarray(top),cv.COLOR_RGB2BGR)
        img=Image.fromarray(cv.cvtColor(self.background[487:693,995:1883],cv.COLOR_BGR2RGB))
        d=ImageDraw.Draw(img)
        text(d,122,33,face,30,WHITE,'c',width=742)
        if verdict:
            # The verdict applies only to the displayed proposition, never to the face.
            label={'fact':'主張','allegation':'指控','question':'提問','opinion':'觀點',
                   'none':'畫面','unclear':'發言'}[kind]
            d.rounded_rectangle((21,81,102,123),7,fill='#393131')
            text(d,61,101,label,23,GOLD,'c','mm')
            subject=claim if claim and kind in ('fact','allegation') else context
            text(d,122,101,subject,29,WHITE,'c',width=742)
            shade,ink={'有證據支持':('#103f3b','#7af1c0'),'與證據矛盾':('#502830','#ff9892'),
                       '證據不足':('#46351d','#ffd184')}.get(verdict,('#1d394f','#b3d8ec'))
            d.rectangle((17,141,869,198),fill='#0f2538')
            d.rounded_rectangle((21,148,181,190),7,fill=shade)
            text(d,101,168,verdict,25,ink,'c','mm')
            codes=refs.split(' · ') if refs else []
            hint=' '.join(codes[:2])+(' +' if len(codes)>2 else '') or qid
            text(d,199,169,check,26,WHITE,'c',width=555)
            text(d,864,169,hint,22,ink,'bold','rm',width=98)
            if not caption:
                caption=context
        else:
            text(d,122,101,context,29,WHITE,'c',width=742)
            text(d,122,169,check or '發言內容須另外核對，畫面人物可能在聆聽。',28,'#c0f4e3','c',width=742)
        self.info=cv.cvtColor(np.asarray(img),cv.COLOR_RGB2BGR)
        img=Image.new('RGBA',(LW,221))
        d=ImageDraw.Draw(img)
        if speaker:
            d.rectangle((38,32,44,61),fill=ICE)
            text(d,60,45,speaker,27,ICE,width=830)
        if caption:
            lines=split_lines(caption,880,36)
            y=122 if len(lines)==1 else 100
            for i,line in enumerate(lines[:2]):
                text(d,38,y+51*i,line,36,WHITE,'c',width=879)
        else:
            text(d,39,132,face,38,WHITE,'c',width=879)
        pixels=np.asarray(img)
        self.msk=cv.merge([pixels[:,:,3]]*3)
        self.sub=cv.multiply(cv.cvtColor(pixels,cv.COLOR_RGBA2BGR),self.msk,scale=1/255)

    def draw(self,src,t,row,pts=None,roi=None):
        self.words(row)
        im=self.background.copy()
        h,w=src.shape[:2]
        view=im[TOP:,:LW]
        if roi is None:
            # Fit uncropped source in the generic player. Captions stay below the picture.
            x,y,a,b=0,0,w,h
            ratio=min(LW/w, (H-TOP-155)/h)
            vw,vh=max(1,round(w*ratio)),max(1,round(h*ratio))
            ox,oy=(LW-vw)//2,(H-TOP-155-vh)//2
            view[:]=(26,17,8)
        else:
            x,y,a,b=roi
            ox=oy=0
            vw,vh=LW,H-TOP
        cv.resize(src[y:b,x:a],(vw,vh),dst=view[oy:oy+vh,ox:ox+vw],interpolation=cv.INTER_LINEAR)
        if pts is not None and np.isfinite(pts).all():
            q=pts[:,:2]*[w,h]
            indices=(q-[x,y])*[vw/(a-x),vh/(b-y)]+[ox,oy]
            left,top=np.floor(indices.min(0)-4).astype(int)
            right,bot=np.ceil(indices.max(0)+5).astype(int)
            l,r,u,v=max(0,left),min(LW,right),max(0,top),min(H-TOP,bot)
            if r>l and v>u:
                area=view[u:v,l:r]
                temp=area.copy()
                mesh(temp,indices-[l,u],False)
                cv.addWeighted(temp,.53,area,.47,0,dst=area)
            boxline(view,indices,19)
            middle=(q.min(0)+q.max(0))/2
            enlarged=(q-middle)*(307/max(1,np.ptp(q,axis=0).max()))+[1674,281]
            mesh(im,enlarged,True)
            mouth,eyes,roll=metrics(q)
            dynamic(im,str(round(mouth))+'%',1018,198,80,WHITE,'num')
            cv.line(im,(1023,254),(1023+int(384*min(1,mouth/100)),254),bgr(ICE),6,AA)
            dot=int(45*t)%360
            for offset in (0,180):
                cv.ellipse(im,(1674,281),(193,193),dot+offset,0,67,bgr(ICE),2,AA)
            values=[(eyes/100,f"{round(eyes)}%"),(roll/50,f"{round(roll)}°")]
        else:
            im[244:319,1497:1852]=self.absent
            dynamic(im,'—',1021,201,63,MUTED,'num')
            values=[(0,"--"),(0,"--")]
        i=round(t*40)
        if self.signal is not None and i<len(self.signal):
            db=max(-90,round(self.signal[i]))
            values.append(((60+db)/60,str(db)))
            loc=np.arange(i-200,i+40)
            keep=(loc>=0)&(loc<len(self.wave))
            pos=np.int32(1016+np.arange(240)*3.54)
            amp=np.int32(40*self.wave[loc[keep]])
            xw=pos[keep]
            segments=np.stack([np.c_[xw,790-amp],np.c_[xw,790+amp]],axis=1)
            cv.polylines(im,segments[loc[keep]<=i],False,bgr(BLUE),2,AA)
            cv.polylines(im,segments[loc[keep]>i],False,(94,75,36),2,AA)
            cv.line(im,(1724,747),(1724,832),bgr(GOLD),2,AA)
        else:
            values.append((0,'--'))
        for j,(val,label) in enumerate(values):
            y=326+56*j
            if val>0:
                cv.line(im,(1140,y),(1140+int(157*min(1,val)),y),bgr(ICE if j<2 else GOLD),8,AA)
            dynamic(im,label,1383 if j==2 else 1431,y,26,WHITE,'bold',True)
        im[487:693,995:1883]=self.info
        dynamic(im,clock(t)+'  /  '+clock(self.total),1880,33,26,WHITE,'bold',True)
        zone=view[-230:]
        if roi:
            cv.multiply(zone,self.fade,dst=zone,dtype=cv.CV_8U)
        sub=view[-221:]
        cv.add(cv.multiply(sub,cv.bitwise_not(self.msk),scale=1/255),self.sub,dst=sub)
        cv.line(im,(LW,TOP),(LW,H-1),(89,57,25),2)
        cv.line(im,(0,H-3),(round(W*t/self.total),H-3),bgr(ICE),4)
        return im
