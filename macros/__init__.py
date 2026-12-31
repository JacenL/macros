"""Macros: a macOS app that plays Roblox games for you, one macro per game.

The shared part (this package) reads the screen (capture + Apple Vision OCR) and
sends tagged keyboard/mouse events; each game has its own package (``sandwich``,
``army``). Nothing is ever injected into Roblox itself.
"""
