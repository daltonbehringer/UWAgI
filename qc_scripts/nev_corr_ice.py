import uwagi
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.dates import DateFormatter
from matplotlib.dates import SecondLocator, MinuteLocator, HourLocator, DayLocator
from uwagi import data_corr

import matplotlib
matplotlib.rcParams['mathtext.fontset'] = 'dejavusans'
matplotlib.rc('font', family='sans serif')

font = {'family': 'sans serif',
        'color':  'black',
        'weight': 'normal',
        'size': 12,
        }
labelsize = 12

iop = 8
leg = 3
# start, end = '202855', '203118'

min_part_size = 100.

indir = '/Users/jbehrin1/Desktop/snowie_data/allKA/'
outdir = '/Users/jbehrin1/Desktop/snowie_data/'
filename_ka = uwagi.get_times(iop) + '.c1.nc'
filename_sd = uwagi.get_times(iop) + '.SD.cdf'
ka = uwagi.read_ka(indir + filename_ka)
sd = uwagi.read_sd(indir + filename_sd)

start, end = uwagi.get_times(iop, leg=leg)[0], uwagi.get_times(iop, leg=leg)[1]

# Join on each file's own UTC timestamps before applying any selection.
from uwagi.utility.utc import object_times, leg_bounds, interval_mask, align_seconds
from uwagi.utility.spectra import threshold_concentration
at, st = object_times(ka), object_times(sd)
ai, si, alignment = align_seconds(at, st, interval_mask(at, *leg_bounds(iop, leg)))
if not len(ai):
    raise ValueError('Requested leg has no common aircraft/spectra observations')
time = at[ai]
t = np.array(ka.fields['HHMMSS'])[ai]
cdp = ka.fields['cdp_lwc'][ai]
nev = ka.fields['nev_lwc'][ai]
nev_tot = ka.fields['nev_twc'][ai]
nev_ice = nev_tot - nev
conc_2ds = threshold_concentration(sd, min_part_size)[si]
conc_2dp = sd.fields['conc_2DP'][si]
known = np.isfinite(conc_2ds) & np.isfinite(conc_2dp)
ind = np.flatnonzero(known & ((conc_2ds > 0.001) | (conc_2dp > 0.001)))
ice = np.full(len(ai), np.nan)
ice[known] = 0
ice[ind] = 1

'''
CORRECTION CODE
'''
ind0 = np.where(np.logical_and(cdp == 0, ice == 0))[0]
mean_diff = np.round(np.mean(nev[ind0] - cdp[ind0]), decimals=4)
print('DIFF: ' + str(mean_diff))
print('START_CORR: ' + str(t[ind0[0]]))
print('END_CORR: ' + str(t[ind0[-1]]))

nev_ice_new = data_corr.nev_corr(ka, iop, var='iwc')[ai]

fig = plt.figure(figsize=(10,4))
ax1 = plt.gca()

x_fmt = DateFormatter("%H%M%S")
ax1.xaxis.set_major_formatter(x_fmt)
ax1.xaxis.set_major_locator(MinuteLocator(interval=2))
ax1.xaxis.set_minor_locator(MinuteLocator(interval=1))

ax1.plot(time, nev_ice, 'r--', linewidth = .75, label = 'Nevzorov')
ax1.plot(time, cdp, 'k:', linewidth = .75, label = 'CDP')
ax1.plot(time, nev_ice_new, 'r-', linewidth = 1, label = 'Corr. Nevzorov')
ax1.plot(time[ind], nev_ice_new[ind], 'bx', markersize = 5, label = r'Ice > 100 $\mu m$')

ax1.set_xlim([time[0], time[-1]])
ax1.set_ylim([np.nanmin(nev_ice)-0.1, np.nanmax(nev_ice)+0.1])

ax1.legend()
ax1.set_title('Ice Water Content Correction' + '\n'
	+ 'IOP ' + str(iop) + ' | ' + str(start) + ' - ' + str(end), fontdict = font)
ax1.set_ylabel(r'Water Content (g$\/$m$^{-3}$)', fontdict = font)
ax1.set_xlabel('Time (HHMMSS, UTC)', fontdict = font)

ax1.grid(True)
ax1.tick_params(axis='both', which='major', direction='in', grid_linestyle='-', grid_alpha=0.5,
    length=7, labelsize=labelsize)
ax1.tick_params(axis='both', which='minor', direction='in', length=4)


# ax2 = ax1.twinx()

# ax2.plot(time, diff, 'b--', linewidth = 1, label = 'Diff')
# ax2.set_ylim([-0.02,0.02])

# ax2.grid(True)
# ax2.tick_params(axis='both', which='major', direction='in', grid_linestyle='--', grid_alpha=0.75,
#     length=7, labelsize=12)
# ax2.tick_params(axis='both', which='minor', direction='in',length=4)


plt.savefig(outdir + 'nev_corr_iwc_' + str(iop) + 
	'_' + str(start) + '_' + str(end), dpi=300, 
	bbox_inches = 'tight', pad_inches = 0.1)

plt.show()