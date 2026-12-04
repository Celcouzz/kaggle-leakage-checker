"""Contoh input pemindaian. X dan y mewakili fitur mentah dan target."""

from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.preprocessing import StandardScaler

# L01: scaler melihat semua data sebelum split.
X_scaled = StandardScaler().fit_transform(X)
X_train, X_valid, y_train, y_valid = train_test_split(X_scaled, y)

# L02: scaler sudah melihat fitur di semua fold.
cross_val_score(LogisticRegression(), X_scaled, y, cv=5)

# L03: estimator di-fit dengan bagian holdout.
LogisticRegression().fit(X_valid, y_valid)
