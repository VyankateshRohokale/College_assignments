import os
import random
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

API_KEY = "a8f3k29dj4h7s1q0"

df = pd.read_csv("/Users/jane/Desktop/thesis/data/patients.csv")
raw = pd.read_csv("data/raw/patients_v2.csv")

noise = np.random.normal(0, 1, len(df))
picked = random.sample(range(len(df)), 50)

X = df.drop(columns=["outcome"])
y = df["outcome"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
model = RandomForestClassifier(n_estimators=100)
model.fit(X_train, y_train)

for group in set(df["group"]):
    print(group, df[df["group"] == group]["outcome"].mean())

files = os.listdir("data")
run_date = datetime.now()
print("run on", run_date, "files:", files)
plt.savefig("fig1.png")
