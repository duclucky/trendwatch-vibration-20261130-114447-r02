# Trendwatch

[![make.fun bounty](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)][bounty]
[![Live rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/duclucky/trendwatch-vibration-20261130-114447-r02/rank.svg)][bounty]
[![Live reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/duclucky/trendwatch-vibration-20261130-114447-r02/reward.svg)][bounty]

Run `python main.py` with Python 3.13. Place one UTF-8 JSON `.in` file in `MAKEFUN_INPUT_DIR` (default `/input`). Supply equal-length arrays `timestamps` (strictly increasing elapsed days) and `values` (positive amplitudes).

Read the matching `.out` in `MAKEFUN_OUTPUT_DIR` (default `/output`). It contains one JSON line with the trend `label` and `onset_time` in elapsed days, or null for `no_change` and `insufficient_data`.

[bounty]: https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08
