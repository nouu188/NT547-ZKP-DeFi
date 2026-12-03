# Build targets for the NT547 paper, report and slides.
.PHONY: all paper report slides clean
all: paper report slides
paper:  ; cd paper  && latexmk main.tex
report: ; cd report && latexmk main.tex
slides: ; cd slides && latexmk slides.tex
clean:
	cd paper  && latexmk -C main.tex
	cd report && latexmk -C main.tex
	cd slides && latexmk -C slides.tex
