# ISPASS figures: every script reads only committed data under defense/data/ and writes
# paper/figs/figN_<name>.{pdf,png}. `make figs` rebuilds all; `make fig4` one of them.
PY  ?= $(CURDIR)/venv/bin/python
FIG := defense/analysis/figures
FIGS := fig1_regime fig2_calibration fig3_timescales fig4_class2 fig5_noise fig6_averaging fig7_summary fig8_class3 fig9_class1

.PHONY: figs $(FIGS) $(patsubst fig%_,fig%,$(FIGS))
figs: $(FIGS)

$(FIGS):
	cd $(FIG) && $(PY) $@.py

fig1: fig1_regime
fig2: fig2_calibration
fig3: fig3_timescales
fig4: fig4_class2
fig5: fig5_noise
fig6: fig6_averaging
fig7: fig7_summary
fig8: fig8_class3
fig9: fig9_class1
