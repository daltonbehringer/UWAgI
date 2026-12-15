'''
Labels function for variables
'''

def get_label(var):
	label = str(var)

	if var == 'lat':
		label = 'Latitude'
	if var == 'lon':
		label = 'Longitude'
	if var == 'temperature':
		label = r'Temperature, $^\circ$C'
	if var == 'dewpoint':
		label = r'Dewpoint Temp., $^\circ$C'
	if var == 'wind_mag':
		label = r'Wind Speed, $m\/s^{-1}$'
	if var == 'wind_dir':
		label = r'Wind Direction, $deg$'
	if var == 'lwc100':
		label = r'Liquid Water Content, $g\/m^{-3}$'
	if var == 'nev_lwc':
		label = r'Nevzorov LWC, $g\/m^{-3}$'
	if var == 'nev_twc':
		label = r'Nevzorov TWC, $g\/m^{-3}$'
	if var == 'nev_iwc':
		label = r'Nevzorov IWC, $g\/m^{-3}$'
	if var == 'cdp_lwc':
		label = r'CDP LWC, $g\/m^{-3}$'
	if var == 'cdp_conc':
		label = r'CDP Total Concentraion, $cm^{-3}$'
	if var == 'lwc_pvm':
		label = r'PVM Liquid Water Content, $g\/m^{-3}$'
	if var == 'mean_vol_diam':
		label = r'Mean Volume Diameter, $\mu m$'
	if var == 'water_content':
		label = r'Water Content (g$\/$m$^{-3}$)'


	return label