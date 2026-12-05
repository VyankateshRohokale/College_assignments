"""Fit a straight line: reaction time against hours slept."""
import random
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

df = pd.read_csv("data/reaction_times.csv")
X_train, X_test, y_train, y_test = train_test_split(
    df[["hours_slept"]], df["reaction_ms"], test_size=0.25, random_state=SEED
)
model = LinearRegression().fit(X_train, y_train)
print("R^2 on held-out data:", round(model.score(X_test, y_test), 3))

Path("results").mkdir(exist_ok=True)
pd.DataFrame({"r2": [model.score(X_test, y_test)]}).to_csv("results/summary.csv", index=False)
plt.scatter(df["hours_slept"], df["reaction_ms"])
plt.savefig("results/fit.png")
