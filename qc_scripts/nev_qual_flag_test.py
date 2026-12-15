"""Headless inspection of distinct liquid, total and ice quality flags."""
import argparse
from pathlib import Path
from netCDF4 import Dataset

from uwagi.utility.utc import read_time,seconds_grid,format_axis
from uwagi.utility.validity import read_numeric


def plot_flags(input_path,*,output=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with Dataset(input_path) as nc:
        times=read_time(nc,input_path)
        flags=[]
        for name in ('lwcflag','twcflag','iwcflag'):
            if name not in nc.variables: raise ValueError(f'{input_path}: missing {name}')
            flags.append(read_numeric(nc.variables[name]))
    grid,flags=seconds_grid(times,*flags)
    fig,ax=plt.subplots(figsize=(10,4))
    for key,values,style in zip(('LWC','TWC','IWC'),flags,('-','--',':')):
        ax.plot(grid,values,linestyle=style,linewidth=1.2,drawstyle='steps-post',label=key+' quality flag')
    format_axis(ax,grid[0],grid[-1])
    if len(grid)>1: ax.set_xlim(grid[0],grid[-1])
    dates=str(grid[0])[:10]+('–'+str(grid[-1])[:10] if str(grid[0])[:10]!=str(grid[-1])[:10] else '')
    ax.set_xlabel(f'Time, UTC · {dates}')
    ax.set_ylabel('Quality flag');ax.set_yticks([0,1,2],['0 · raw','1 · evaluated','2 · suspect'])
    ax.set_ylim(-.15,2.15);ax.legend();ax.grid(alpha=.25)
    fig.tight_layout()
    if output is not None:
        output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
        fig.savefig(output,dpi=150)
    return fig,ax


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try: fig,_=plot_flags(args.input,output=args.output)
    except (ValueError,OSError) as exc: parser.error(str(exc))
    import matplotlib.pyplot as plt
    plt.close(fig)
    print(f'Saved {args.output}')


if __name__=='__main__': main()
