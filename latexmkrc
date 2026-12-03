# Shared latexmk config: run `latexmk` inside paper/, report/ or slides/.
# Makes the vendored IEEEtran class/style in ../latex visible to every document.
ensure_path('TEXINPUTS', '../latex//');
ensure_path('BSTINPUTS', '../latex//');
ensure_path('BIBINPUTS', '../bib//');
$pdf_mode = 1;
$pdflatex = 'pdflatex -interaction=nonstopmode -halt-on-error -file-line-error %O %S';
$bibtex_use = 2;
@generated_exts = (@generated_exts, 'nav', 'snm', 'vrb', 'synctex.gz', 'run.xml', 'bbl');
