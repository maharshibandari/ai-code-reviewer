"""Tiny rule engine."""


def evaluate_expression(expression, value):
    return eval(expression, {}, {"value": value})


def evaluate_rule(rule, value):
    return rule(value)
