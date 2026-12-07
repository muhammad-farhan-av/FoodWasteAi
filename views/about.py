"""About: what the agent is, how it works and what its limits are."""
from __future__ import annotations

import streamlit as st

import settings
from look import style

style.heading("System", "About FoodWaste AI", settings.FULL_TITLE.split(": ", 1)[1])

st.markdown("""
College canteens cook in the morning for students who arrive later, and nobody knows exactly how many
will come. Kitchens protect themselves by cooking extra, and much of the extra is thrown away. FoodWaste AI
is an agent that plans each day's quantities from the calendar, the weather, campus events and past sales,
and then learns from what really happened.
""")

st.subheader("The agent cycle")
steps = [
    ("SENSE", "Reads the date, weather and choices; fills the day type, events and menu from the calendar and menu card."),
    ("RECALL", "Finds recent same-weekday sales of each dish, preferring the manager's own log."),
    ("FORECAST", "A gradient-boosting model predicts demand; past errors give a likely range (P10-P90)."),
    ("DECIDE", "Chooses the quantity with the lowest expected cost (newsvendor rule) and splits quick dishes into batches."),
    ("GUARD", "Rules check unusual inputs, cap or flag big jumps and add food-safety handling for leftovers."),
    ("ADVISE", "Picks waste-cutting tips that fit the day."),
    ("RECORD", "Saves the plan and the full reasoning to the SQLite ledger."),
    ("REVIEW / LEARN", "After service, compares plan with reality and corrects its own bias for each dish."),
]
st.html("".join(f'<div class="fw-step"><div class="tag">{a}</div><div>{b}</div></div>' for a, b in steps))

st.subheader("PEAS description")
st.table({
    "Performance": ["Less food left over, students served, low forecast error, plans the kitchen can follow"],
    "Environment": ["A college canteen: menu, academic calendar, weather, events, students"],
    "Actuators": ["Cooking plan per dish, batch schedule, warnings, tips, saved records"],
    "Sensors": ["Manager's inputs, calendar file, menu card, sales history, logged actuals"],
})

st.subheader("Limits")
st.markdown(f"""
- The history file is **synthetic**: it imitates a canteen of about 1,200 students. Real use needs a few
  weeks of the canteen's own logged numbers.
- The money figures use the menu card's costs, plus Rs {settings.GOODWILL_COST:.0f} of goodwill for every
  student turned away. The CO2e figure assumes {settings.CO2E_PER_KG} kg CO2e per kg of food wasted and
  {settings.PLATE_WEIGHT_KG:.2f} kg per plate. Both are assumptions, shown as such.
- Food-safety notes are general guidance; the canteen's own food-safety rules come first.
""")
st.caption("Built with Python, scikit-learn, Streamlit, Plotly and SQLite.")
