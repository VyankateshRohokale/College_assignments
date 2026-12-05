import os

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split

np.random.seed(0)

print("data files:", os.listdir("data"))
df = pd.read_csv("data/plants.csv")
X_train, X_test, y_train, y_test = train_test_split(df[["light", "water"]], df["height"], test_size=0.2)
model = LinearRegression().fit(X_train, y_train)
print("R^2:", round(model.score(X_test, y_test), 3))
