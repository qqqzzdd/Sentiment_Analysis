import statsmodels.tsa.stattools as ts
from sklearn.metrics import normalized_mutual_info_score
from matplotlib.ticker import Formatter
from matplotlib import pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.formula import api as smf

plt.rcParams['font.sans-serif'] = ['STSong']
plt.rcParams['axes.unicode_minus'] = False
plt.style.use('seaborn-v0_8')


class MyFormatter(Formatter):
    def __init__(self, dates, fmt='%Y-%m-%d-%H:%M'):
        self.dates = dates
        self.fmt = fmt

    def __call__(self, x, pos=0):
        'Return the label for time x at position pos'
        ind = int(np.round(x))
        if ind >= len(self.dates) or ind < 0:
            return ''

        return self.dates[ind].strftime(self.fmt)


def factor_plot(data: pd.DataFrame, dataset: pd.Series, target_name: str = 'mid_chg_120', window=7200):
    factor_name = dataset.name
    dataset_sd = ((dataset - dataset.mean()) / dataset.std())
    dataset_sd = pd.Series(np.where((dataset_sd > 3) & (dataset_sd.notnull()), 3, dataset_sd), index=dataset_sd.index,
                           name=factor_name)
    dataset_sd = pd.Series(np.where((dataset_sd < -3) & (dataset_sd.notnull()), -3, dataset_sd), index=dataset_sd.index,
                           name=factor_name)

    target_list_time = [10, 20, 60, 120, 600, 1200, 3600, 7200]
    pctchg_df = pd.DataFrame(index=data.index)
    chg_df = pd.DataFrame(index=data.index)

    mid = (data['BidPrice1'] + data['AskPrice1']) / 2
    fair_price = (data['BidPrice1'] * data['AskQty1'] + data['AskPrice1'] * data['BidQty1']) / (
                data['AskQty1'] + data['BidQty1'])
    target_list_time = [10, 20, 60, 120, 600, 1200, 3600, 7200]
    # pct change
    for target_time in target_list_time:
        pctchg_df.loc[:, 'mid_chg_' + str(target_time)] = mid.pct_change(target_time).shift(-target_time) * 100
        pctchg_df.loc[:, 'fair_chg_' + str(target_time)] = fair_price.pct_change(target_time).shift(-target_time) * 100
    # change
    for target_time in target_list_time:
        chg_df.loc[:, 'mid_chg_' + str(target_time)] = np.log(mid).diff(target_time).shift(-target_time)
        chg_df.loc[:, 'fair_chg_' + str(target_time)] = np.log(fair_price).diff(target_time).shift(-target_time)
    adf_result = ts.adfuller(dataset.dropna(), autolag='AIC')
    # origin data trend
    fig = plt.figure(figsize=(25, 18), dpi=70)
    plt.subplot(6, 3, (1, 2))
    plt.title(f'{dataset.name} TREND')
    formatter1 = MyFormatter(dataset.index)
    plt.gca().xaxis.set_major_formatter(formatter1)
    # plt.gca().xaxis.set_major_locator(ticker.MultipleLocator(50))
    plt.scatter(np.arange(len(dataset)), dataset, color='lightsteelblue', s=3)

    plt.xlim(0, len(dataset))
    plt.legend(['ORIGIN'])

    # origin data distribution
    plt.subplot(6, 3, 3)
    plt.title('DISTRUBUTION')
    plt.hist(dataset, bins=200, orientation='horizontal', color='tan')
    # sd data trend
    plt.subplot(6, 3, (4, 5))
    formatter2 = MyFormatter(dataset_sd.index)
    plt.gca().xaxis.set_major_formatter(formatter2)
    plt.scatter(np.arange(len(dataset_sd)), dataset_sd, color='steelblue', s=3)
    plt.xlim(0, len(dataset))
    plt.legend(['STANDARD'])

    # sd data distribution
    plt.subplot(6, 3, 6)
    plt.hist(dataset_sd, bins=200, orientation='horizontal', color='goldenrod')

    plt.subplot(6, 3, (7, 8))
    formatter1 = MyFormatter(dataset.index)
    plt.gca().xaxis.set_major_formatter(formatter1)
    # plt.gca().xaxis.set_major_locator(ticker.MultipleLocator(50))
    plt.scatter(np.arange(len(chg_df)), chg_df[target_name], color='dimgrey', s=3)
    plt.xlim(0, len(chg_df))w, 'IR'] = round(ic_w.mean() / ic_w.std(), 4)
    ax5.plot(ic_ir_df['IC_MEot(ic_ir_df['IR'], color='green', label='IR')
    ax5.set(xlabel=f'WINDOW', ylabel='IC_MEAN')
    ax6.set(ylabel='IR')
    # ax5.legend()
    # ax6.legend()
    h1, l1 = ax5.get_legend_handles_labels()
    h2, l2 = ax6.get_legend_handles_labels()
    plt.legend(h1 + h2, l1 + l2, loc='upper left', ncol=1)

    ax3 = plt.subplot(6, 3, (16, 17))
    backtest_df = pd.concat([dataset_sd, chg_df[target_name]], axis=1).dropna()
    x_percent = np.unique(np.percentile(backtest_df[factor_name], q=[10, 20, 30, 40, 50, 60, 70, 80, 90], axis=0))
    x_percent = np.insert(x_percent, 0, -np.inf)
    x_percent = np.append(x_percent, np.inf)
    x_signal = pd.cut(backtest_df[factor_name],
                      bins=x_percent,
                      labels=list(range(1, len(x_percent)))).astype(int)
    profit_list = []
    profit_sum_list = []
    for i in range(len(x_percent) - 1):
        profti = backtest_df[target_name].copy()
        profti.loc[x_signal != (i + 1)] = 0
        profit_list.append(profti)
        profit_sum_list.append(profti.sum())

    formatter = MyFormatter(backtest_df.index)
    ax3.xaxis.set_major_formatter(formatter)
    colors = ['DimGray', 'Crimson', 'Wheat', 'Orange', 'Gold', 'Green', 'Turquoise', 'SteelBlue', 'DarkMagenta',
              'Indigo']
    for i in range(len(x_percent) - 1):
        ax3.plot(np.arange(len(backtest_df)), profit_list[i].cumsum(), label=i, color=colors[i])
    # ax.set(xlabel=f'SHARPE={round(sharp,4)}',ylabel='PROFIT')
    ax3.legend()

    ax4 = plt.subplot(6, 3, 18)
    ax4.bar(x=np.arange(len(profit_sum_list)), height=profit_sum_list)
    # fig.autofmt_xdate()
    plt.tight_layout()
    # plt.show()
    plt.savefig('test_factor.png')


if __name__ == "__main__":
    # 模拟参数
    np.random.seed(10)
    n = 100000
    last_price = 100.0  # 假设最新成交价在100附近
    tick_size = 0.01  # 最小价格变动单位（如股票）
    lot_size = 100  # 每笔挂单最小单位（如100股）

    index = pd.date_range(start=pd.to_datetime('2022-01-01'), freq="100ms", periods=n)

    data = []
    for _ in range(n):
        mid = round(100 + np.random.uniform(-1, 1), 2)
        bp = round(mid - 0.01 * np.random.randint(1, 10), 2)
        ap = round(mid + 0.01 * np.random.randint(1, 10), 2)
        bq = np.random.randint(50, 300) * 100
        aq = np.random.randint(50, 300) * 100
        data.append([bp, bq, ap, aq])
    l1_data = pd.DataFrame(data, columns=['BidPrice1', 'BidQty1', 'AskPrice1', 'AskQty1'], index=index)
    l1_data.plot()

    factor = pd.Series(np.random.rand(n), index=index, name="f1")

    factor_plot(l1_data, factor, target_name='mid_chg_120', window=7200)