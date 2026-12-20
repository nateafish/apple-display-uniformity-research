"""Private charts only, never store generated files in the repository."""
import json
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, AsinhNorm
from matplotlib.patches import Rectangle
import numpy as np
from bcal_camera import NEAR, mirror

navy,red,teal = '#183650','#A63A50','#1E706E'
cmap = LinearSegmentedColormap.from_list('change',[navy,'#73A6C0','#FAF9F4','#E0977B',red],512)
cmap.set_bad('#4F535C')
mpl.rcParams.update({'font.family':['Times New Roman','Songti SC'],'font.size':11,
                     'text.color':navy,'axes.labelcolor':navy,'axes.edgecolor':navy,
                     'xtick.color':navy,'ytick.color':navy,'axes.spines.top':False,
                     'axes.spines.right':False,'svg.fonttype':'path','axes.linewidth':.55})


def save(fig,dest,stem):
    for ext in ('png','svg'):
        fig.savefig(dest/(stem+'.'+ext),dpi=300,facecolor='white')
    plt.close(fig)


def cell(fig,box,z,style,title,ticks,mode='full',bar=.032):
    x,y,w,h = box
    ax = fig.add_axes(box)
    mesh = ax.pcolormesh(z,**style)
    ax.invert_yaxis()
    ax.tick_params(length=2,labelsize=9,pad=3)
    ax.set_xticks([0,14,28,42,56] if mode=='full' else [0,2,4,6,8,10])
    ax.set_yticks([0,9,18,27,36] if mode=='full' else [0,2,4,6,8],None if mode=='full' else [2,4,6,8,10])
    fig.text(x,y+h+.014,title,fontsize=13)
    cb = fig.colorbar(mesh,cax=fig.add_axes([x,y-bar-.015,w,.011]),orientation='horizontal',ticks=ticks,
                      extend='both' if 'vmin' in style else 'neither')
    cb.ax.set_xticks(ticks, [str(int(v)) for v in ticks])
    cb.ax.minorticks_off()
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=2,pad=2,labelsize=9)
    return ax


def raw_maps(g,t,dest):
    fig=plt.figure(figsize=(14,8.45))
    fig.text(.055,.942,'这块内屏的六张原厂分区表',fontsize=22)
    fig.text(.055,.894,'J604    /    BCAL v1    /    56 列 × 36 行    /    颜色表示存储的有符号数值，按文件列序从左到右排列',fontsize=12)
    for i,z in enumerate(g.transpose(2,0,1)):
        x=.054+.317*(i%3)
        y=.577-.398*(i//3)
        med=np.median(z)
        # Show all values, including edges, with a monotone asinh colour scale.
        scale=[4,100,65,270,470,800][i]
        norm=AsinhNorm(linear_width=scale,vmin=z.min(),vmax=z.max())
        colors=LinearSegmentedColormap.from_list('raw',[(0,navy),(float(norm(med)),'#FAF9F4'),(1,red)],512)
        ticks=[[int(z.min()),-26,-19,-15,int(z.max())],
               [int(z.min()),-600,-300,-120,int(z.max())],
               [-28,0,50,150,350,706],[-204,0,200,600,1400,3040],
               [-389,0,300,900,1900,4095],[-689,0,500,1500,2700,4095]][i]
        ticks=sorted(set([int(z.min()),int(z.max())]+[k for k in ticks[1:-1] if z.min()<k<z.max()]))
        label=('双轴表  ·  第 '+str(i+1)+' 项') if i<2 else ('电流轴  ·  工作点 '+str(int(t[i-2])))
        ax=cell(fig,[x,y,.263,.282],z,dict(cmap=colors,norm=norm),'S%d     %s'%(i+1,label),ticks)
        ax.add_patch(Rectangle((25,.03),6,.94,edgecolor='#252A30',fill=False,lw=1.1,clip_on=False))
    fig.text(.054,.054,'顶行小框为刘海对应的六格。每图以本表中位数为浅色，色标采用非线性刻度以保留边缘极值。请按各色标读数。',fontsize=11)
    fig.text(.054,.022,'S1、S2 属于 1 × 2 的双轴表。S3 至 S6 属于四点电流表。工作点为内部计数，六张图均不表示屏幕亮度百分比。',fontsize=11)
    save(fig,dest,'BCAL-six')


def comparison(g,t,photos,dest):
    z,q,_=photos['re106_white']
    u=1+g[...,5]/t[3]
    def center(a):
        return 100*(a/np.median(a[2:34,3:53])-1)
    a,b=center(u),center(z)
    a[~np.isfinite(b)]=np.nan
    p=100*np.expm1(mirror(np.log(u))[NEAR])
    obs=100*np.expm1(q[NEAR]/100)
    diff=obs-p
    fig=plt.figure(figsize=(14,9.85))
    fig.text(.055,.949,'原厂分区偏移与相机白场相差多少',fontsize=22)
    fig.text(.055,.908,'J604    /    EOS 90D · 50 mm    /    无软件遮罩    /    假设原厂低列号在左，按第 6 项与工作点相加估算，未用照片拟合',fontsize=12)
    fig.text(.055,.858,'整屏分布     各自相对去边后中位数的变化。绿框标出刘海下方，灰格无有效相机值。',fontsize=12,color=teal)
    for i,(zv,title) in enumerate(zip([a,b,b-a],['原厂 S6 加法模型（%）','相机白场（%）','实拍减模型（百分点）'])):
        ax=cell(fig,[.054+i*.317,.556,.261,.239],zv,dict(cmap=cmap,vmin=-16,vmax=16),title,[-16,-8,0,8,16])
        ax.add_patch(Rectangle((18,2),20,8,edgecolor=teal,fill=False,lw=1.4))
    fig.text(.055,.422,'刘海下方 80 对区域     横轴从中线向外，纵轴从屏顶向下。每格比较左右等距两区，正值表示左侧更高。',fontsize=12,color=teal)
    for i,(zv,title) in enumerate(zip([p,obs,diff],
            ['模型左高 %.2f%%'%p.mean(),'实拍左高 %.2f%%'%obs.mean(),
             '逐对平均绝对差 %.2f 个百分点'%abs(diff).mean()])):
        lim=6 if i==2 else 16
        ax=cell(fig,[.054+i*.317,.126,.261,.236],zv,dict(cmap=cmap,vmin=-lim,vmax=lim),title,
                np.linspace(-lim,lim,5),mode='near')
        for (j,k),v in np.ndenumerate(zv):
            ax.text(k+.5,j+.5,'%.1f'%v,ha='center',va='center',fontsize=8.8,
                    color='white' if abs(v)>lim*.66 else '#172E44')
    fig.text(.055,.014,'近区左右差 = 100 ×（左 / 右 − 1）。右下图红色表示实拍差异更大，蓝色表示模型差异更大。色标两端截色，数字保留原值。',fontsize=10.5)
    save(fig,dest,'BCAL-vs-white')


def render(grid,taps,photos,dest):
    dest.mkdir(parents=True,exist_ok=True)
    raw_maps(grid,taps,dest)
    comparison(grid,taps,photos,dest)
    template=Path(__file__).with_name('bcal_atlas.html')
    if template.exists():
        data=dict(g=grid.astype(int).tolist(),t=taps.tolist(),
                  photos={k:[[round(float(x),8) if np.isfinite(x) else None for x in row]
                             for row in z] for k,(z,_,_) in photos.items()})
        (dest/'BCAL-explorer.html').write_text(template.read_text().replace('/*DATA*/null',
              json.dumps(data,allow_nan=False,separators=(',',':'))))
