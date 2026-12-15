"""UWAgI public API; load readers and plotting code only when requested."""

from importlib import import_module

_EXPORTS = {
    "read_ka": (".readers.read_ka", "read_ka"),
    "read_seeder": (".readers.read_seeder", "read_seeder"),
    "read_sd": (".readers.read_sizedist", "read_sd"),
    "read_2DS": (".readers.read_2DS", "read_2DS"),
    "read_2DP": (".readers.read_2DP", "read_2DP"),
    "sd_to_csv": (".utility.csv_out", "sd_to_csv"),
    "sd_time_csv": (".utility.csv_out", "sd_time_csv"),
    "ts_to_csv": (".utility.csv_out", "ts_to_csv"),
    "get_times": (".utility.iop", "get_times"),
    "get_plume": (".utility.plume", "get_plume"),
    "get_out_plume": (".utility.plume", "get_out_plume"),
    "nev_corr": (".utility.data_corr", "nev_corr"),
    "plot_sd": (".plot.plot", "plot_sd"),
    "plot_sd_hov": (".plot.plot", "plot_sd_hov"),
    "plot_ts": (".plot.plot", "plot_ts"),
    "data_corr": (".utility.data_corr", None),
    "distance": (".utility.distance", None),
    "plot": (".plot.plot", None),
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(name)
    module_name, attribute = _EXPORTS[name]
    module = import_module(module_name, __name__)
    value = getattr(module, attribute) if attribute else module
    globals()[name] = value
    return value
