import seaborn as sns
import scipy.stats as st
import pandas as pd

table = pd.read_excel("C:\\Users\\Jane\\Documents\\results_final_v3.xlsx")
sns.heatmap(table.corr())
print(st.ttest_ind(table["a"], table["b"]))
