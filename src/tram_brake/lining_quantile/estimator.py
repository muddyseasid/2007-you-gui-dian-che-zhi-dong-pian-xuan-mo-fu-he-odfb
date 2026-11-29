def train_core(x, y):
    from sklearn.linear_model import QuantileRegressor
    return QuantileRegressor(quantile=.2, alpha=.025, solver='highs').fit(x, y)

def model_value(model, x, ref):
    return model.predict(x)[0]
