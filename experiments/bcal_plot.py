"""Private visual comparison of two standardized mirror-difference fields."""
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle
import numpy as np
from bcal_camera import residual


def plot(x, y, dest):
    dest.mkdir(exist_ok=True,parents=True)
    navy, red, teal = '#1B365D', '#A63A50', '#2B7A78'
    mpl.rcParams.update({'font.family':['Times New Roman','Songti SC'], 'font.size':11,
                         'text.color':navy, 'axes.labelcolor':navy, 'axes.edgecolor':navy,
                         'xtick.color':navy, 'ytick.color':navy, 'axes.spines.top':False,
                         'axes.spines.right':False, 'svg.fonttype':'path'})
    fig = plt.figure(figsize=(10,8.6), facecolor='white')
    cmap = LinearSegmentedColormap.from_list('diff',[navy,'#88B5C8','#FAF9F4','#DB9285',red])
    fig.text(.07,.947,'内屏左右差与原厂背光表的空间分布',fontsize=20)
    fig.text(.07,.907,'J604     /     白场原屏     /     EOS 90D · 50 mm     /     每格代表中线两侧等距的一对区域',fontsize=11)
    fig.text(.214,.848,'原厂 BCAL 第 3 项',ha='center',fontsize=14)
    fig.text(.536,.848,'相机白场',ha='center',fontsize=14)
    near = np.s_[:8,:10]
    for i,(a,b) in enumerate([(x,y),(residual(x[near]),residual(y[near]))]):
        top, height = [(.821,.405),(.344,.205)][i]
        for j,z in enumerate([a,b]):
            v = (z-z.mean())/z.std()
            ax = fig.add_axes([.085+.322*j,top-height,.258,height])
            h,w = z.shape
            cm = ax.pcolormesh(np.arange(w+1),np.arange(2,h+3),v,cmap=cmap,vmin=-2.5,vmax=2.5)
            ax.set_ylim(h+2,2)
            ax.set_xticks(np.arange(0,w+1,5 if i==0 else 2))
            ax.set_yticks([2,10,18,26,34] if i==0 else [2,4,6,8,10])
            ax.tick_params(length=3,labelsize=10)
            if not i:
                ax.add_patch(Rectangle((.04,2.05),9.91,7.91,fill=False,edgecolor=teal,lw=1.7))
            else:
                ax.set_xlabel('距中线的分区数',fontsize=11)
            if j==0:
                ax.set_ylabel('距屏顶的分区数',fontsize=11)
        xpos = .706
        fig.text(xpos,top-.023,['内屏去边后  800 对','刘海下方  80 对'][i],fontsize=14,color=teal)
        fig.text(xpos,top-.074,'r = %.3f'%np.corrcoef(a.ravel(),b.ravel())[0,1],fontsize=21)
        fig.text(xpos,top-.123,
                 ['两图各自按左右差着色。\n绿框标出下方放大的区域。','放大后，分别去掉行均值和\n列均值，再加回整体均值。'][i],
                 fontsize=10.5,linespacing=1.55)
    fig.text(.706,.634,'绿框内原始左右差   r = %.3f'%np.corrcoef(x[near].ravel(),y[near].ravel())[0,1],fontsize=11,color=teal)
    cax = fig.add_axes([.71,.52,.219,.018])
    cb = fig.colorbar(cm,cax=cax,orientation='horizontal',ticks=[-2,-1,0,1,2],extend='both')
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=10,length=2)
    fig.text(.706,.563,'各图分别标准化（单位为标准差）',fontsize=10.5)
    fig.text(.07,.033,'左减右。相机取 100 × ln（左 / 右）。第 3 项按存储次序选作示例，物理单位及实际启用状态未知。',fontsize=10)
    for ext in ('png','svg'):
        fig.savefig(dest/('BCAL-camera.'+ext),dpi=300)
    plt.close(fig)
