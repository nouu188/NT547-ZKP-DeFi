# Verified literature: ZK proofs for non-polynomial functions in DeFi

Scope: non-linear functions (exp, ln, sqrt, sigmoid) in ZK circuits; lookup tables vs. polynomial approximation with range reduction; proof systems (Groth16, PLONK, UltraHonk/Noir); related MPC work.

Verification method and limits:
- DBLP (`dblp.org/search` and `dblp.org/rec/*.bib`) is behind an Anubis bot challenge from this environment, so **no DBLP record was used**.
- Entries with a DOI were checked through the Crossref API; their BibTeX comes from `api.crossref.org/works/<DOI>/transform/application/x-bibtex`.
- ePrint, arXiv and USENIX entries have no Crossref record. Their metadata was read from the ePrint/arXiv/USENIX pages (WebFetch, or curl on the HTML page). Their BibTeX was assembled by hand from those fields, because the `.bib` endpoints were blocked. Pages are left out where they were not retrieved.
- Several ACM/IEEE/Springer landing pages returned HTTP 403, so some abstracts come from the authors' preprint copy or an indexed summary. Each row says where its abstract came from.

## 1. Verified sources

| key | year | title | venue | one-line method | key result relevant to us | relation to our paper | verified via |
|---|---|---|---|---|---|---|---|
| garg2022succinct | 2022 | Succinct Zero Knowledge for Floating Point Computations | ACM CCS 2022 | Relative-error model for floating-point in ZK; generic compiler from commit-and-prove to succinct ZK | Prover time grows only logarithmically in precision w (per the authors' full-text copy) | Closest published analogue to fixed-point/float range handling | https://api.crossref.org/works/10.1145/3548606.3560653 ; https://doi.org/10.1145/3548606.3560653 ; full text at https://par.nsf.gov/servlets/purl/10408517 |
| liu2021zkcnn | 2021 | zkCNN: Zero Knowledge Proofs for Convolutional Neural Network Predictions and Accuracy | ACM CCS 2021 | Sumcheck protocols for convolutions and FFT, linear prover time | Reports VGG16 proof in about 88 s; 341 KB proof (per ePrint 2021/673 abstract, via search summary) | Baseline for polynomial/sumcheck-style ML proving; no lookup tables | https://api.crossref.org/works/10.1145/3460120.3485379 ; ePrint https://eprint.iacr.org/2021/673 |
| chen2024zkml | 2024 | ZKML: An Optimizing System for ML Inference in Zero-Knowledge Proofs | EuroSys 2024 | Compiler from TensorFlow to halo2 circuits with gadgets for non-linear ops | Models up to about 5x larger than prior work; up to 131% faster (per authors' copy at ddkang.github.io, via search summary) | Compiler-level handling of non-linear ops; comparable to our Circom/Noir pipeline | https://api.crossref.org/works/10.1145/3627703.3650088 ; https://doi.org/10.1145/3627703.3650088 |
| sun2024zkllm | 2024 | zkLLM: Zero Knowledge Proofs for Large Language Models | ACM CCS 2024 | tlookup, a parallel lookup argument for non-arithmetic tensor ops; zkAttn | Full inference proof for a 13B model in under 15 min; proof under 200 kB (arXiv abstract) | Direct evidence that lookup arguments cover exp/softmax-type ops at scale | https://api.crossref.org/works/10.1145/3658644.3670334 ; arXiv https://arxiv.org/abs/2404.16109 |
| kang2022scaling | 2022 | Scaling up Trustless DNN Inference with Zero-Knowledge Proofs | arXiv preprint (no venue stated) | ZK-SNARK verification of ImageNet-scale DNN inference | First practical ImageNet-scale non-interactive verification (authors' claim) | Motivating DeFi/ML-oracle use case; benchmarks for proof cost | https://arxiv.org/abs/2210.08674 |
| weng2021mystique | 2021 | Mystique: Efficient Conversions for Zero-Knowledge Proofs with Applications to Machine Learning | USENIX Security 2021, pp. 501–518 | Conversions between arithmetic/Boolean and fixed/floating point inside a ZK proof | Proves ResNet-101 inference; 0.02% accuracy drop on CIFAR10 (authors' claim) | Direct prior work on fixed-point/float conversion inside ZK | https://www.usenix.org/conference/usenixsecurity21/presentation/weng |
| bellesmunoz2023circom | 2023 | Circom: A Circuit Description Language for Building Zero-Knowledge Applications | IEEE TDSC 20(6), pp. 4733–4751 | Constraint-level DSL compiling to R1CS, WASM and C++ witness code; circomlib | Defines the front end used for the Circom/Groth16 pipeline | Our Circom/Groth16 toolchain reference | https://api.crossref.org/works/10.1109/tdsc.2022.3232813 ; https://doi.org/10.1109/tdsc.2022.3232813 |
| rathee2021sirnn | 2021 | SiRnn: A Math Library for Secure RNN Inference | IEEE S&P 2021, pp. 1003–1020 | 2PC protocols for math functions using lookup tables and mixed bitwidths | Up to 423x less communication than generic 2PC for these functions (authors' claim) | MPC analogue of "lookup for exp/sqrt/sigmoid"; supports the lookup side of the trade-off | https://api.crossref.org/works/10.1109/sp40001.2021.00086 ; ePrint https://eprint.iacr.org/2021/459 ; arXiv https://arxiv.org/abs/2105.04236 |
| rathee2020cryptflow2 | 2020 | CrypTFlow2: Practical 2-Party Secure Inference | ACM CCS 2020, pp. 325–342 | 2PC framework with new comparison and division protocols | About 10x less communication and 20–30x speedup over prior work (per ePrint 2020/1002 abstract) | Non-linear primitives (comparison, division) in MPC | https://api.crossref.org/works/10.1145/3372297.3417274 ; ePrint https://eprint.iacr.org/2020/1002 |
| mohassel2017secureml | 2017 | SecureML: A System for Scalable Privacy-Preserving Machine Learning | IEEE S&P 2017, pp. 19–38 | 2PC training with MPC-friendly polynomial replacements for sigmoid/softmax | Scales to millions of samples; first privacy-preserving NN training system (authors' claim) | Origin of polynomial replacement of sigmoid, the approximation side of our comparison | https://api.crossref.org/works/10.1109/SP.2017.12 ; ePrint https://eprint.iacr.org/2017/396 |
| zapico2022caulk | 2022 | Caulk: Lookup Arguments in Sublinear Time | ACM CCS 2022, pp. 3121–3134 | Lookup argument with prover time sublinear in table size | Prover O(m² + m log N); needs O(N log N) preprocessing (ePrint 2022/621) | Lookup cost model: table size matters only sublinearly | https://api.crossref.org/works/10.1145/3548606.3560646 ; ePrint https://eprint.iacr.org/2022/621 |
| gabizon2019plonk | 2019 | PLONK: Permutations over Lagrange-bases for Oecumenical Noninteractive arguments of Knowledge | ePrint 2019/953 (preprint) | Universal SNARK using evaluations on a subgroup and a permutation argument | Lower prover running time than Sonic (per the ePrint abstract) | Proof-system choice for the Noir/UltraHonk side | https://eprint.iacr.org/2019/953 |
| groth2016size | 2016 | On the Size of Pairing-Based Non-interactive Arguments | EUROCRYPT 2016, pp. 305–326 | Pairing-based zk-SNARK with asymmetric pairings | Proof consists of 3 group elements, verified with 3 pairings (per the ePrint 2016/260 abstract) | Groth16 proof system used in the Circom pipeline | https://api.crossref.org/works/10.1007/978-3-662-49896-5_11 ; ePrint https://eprint.iacr.org/2016/260 |
| gabizon2020plookup | 2020 | plookup: A simplified polynomial protocol for lookup tables | ePrint 2020/315 (preprint) | Checks a committed polynomial's values against a table via three auxiliary commitments | Auxiliary commitments of degree n, versus d log n for BCGJM; applies to batched range proofs (per abstract) | Canonical PLONK-native lookup; direct competitor of polynomial approximation | https://eprint.iacr.org/2020/315 |
| eagen2022cq | 2022 | cq: Cached quotients for fast lookups | ePrint 2022/1763 (preprint) | Lookup protocol built on homomorphic table commitments | Prover O(n log n) after O(N log N) preprocessing (per abstract) | Lookup cost model for large tables | https://eprint.iacr.org/2022/1763 |
| habock2022multivariate | 2022 | Multivariate lookups based on logarithmic derivatives | ePrint 2022/1530 (preprint) | logUp: one multiplicity function via logarithmic derivatives, for multi-column lookups | Single-column performance comparable to Plookup; batched lookups 1.5–4x cheaper prover oracles (author's estimate) | Lookup variant for batched table access (e.g., many exp evaluations) | https://eprint.iacr.org/2022/1530 |
| setty2023unlocking | 2023 | Unlocking the lookup singularity with Lasso | ePrint 2023/1216 (preprint) | Lasso: lookup argument with cost driven by lookups, using Spark-style sparse commitments | Allows much larger tables than prior schemes; structured tables need no commitment | Large-table lookups (e.g., 16-bit exp/sigmoid tables) | https://eprint.iacr.org/2023/1216 |
| arun2023jolt | 2023 | Jolt: SNARKs for Virtual Machines via Lookups | ePrint 2023/1217 (preprint) | Maps ISA instructions to lookups into one large table, validated with Lasso | Prover cost dominated by about six 256-bit field elements per CPU step (authors' claim) | Shows lookups as a general-purpose primitive; comparison point for table-heavy designs | https://eprint.iacr.org/2023/1217 |
| chaliasos2024sok | 2024 | SoK: What Don't We Know? Understanding Security Vulnerabilities in SNARKs | USENIX Security 2024, pp. 3855–3872 | Systematization of 141 real SNARK vulnerabilities into a taxonomy | Taxonomy and recommendations for SNARK implementers | Motivates correctness testing of our circuits (e.g., range/overflow bugs) | https://www.usenix.org/conference/usenixsecurity24/presentation/chaliasos |
| ernstberger2024zkbench | 2024 | zk-Bench: A Toolset for Comparative Evaluation and Performance Benchmarking of SNARKs | SCN 2024 (LNCS), pp. 46–72 | Benchmarking framework and cost estimator across libraries and curves | Hardware-dependent performance differences of up to 40–50% across tools (ePrint 2023/1503) | Methodology reference for our prover-cost benchmarks | https://api.crossref.org/works/10.1007/978-3-031-71070-4_3 ; ePrint https://eprint.iacr.org/2023/1503 |

Verified but excluded to respect the 20-entry cap: HyperPlonk (`10.1007/978-3-031-30617-4_17`, EUROCRYPT 2023, via Crossref); the Noir documentation (https://noir-lang.org/docs/, the Noir description was read from the page; `docs.noir-lang.org` did not resolve); and the EZKL documentation (https://docs.ezkl.xyz/, read via WebFetch; it does not discuss lookups or approximations of non-linear functions).

## 2. Synthesis

**Costs of non-linear functions.** In a ZK circuit every non-arithmetic operation has to be encoded as field constraints, so the question is what that encoding costs. The retrieved literature falls into three groups. (1) Fixed- and floating-point handling: Mystique [weng2021mystique] converts between fixed and floating point inside a proof, and Garg et al. [garg2022succinct] show that a relative-error model gives a succinct system whose prover cost grows only logarithmically in precision. (2) Lookup arguments: Caulk [zapico2022caulk] is sublinear in table size, cq [eagen2022cq] reaches O(n log n) after one-time preprocessing, plookup [gabizon2020plookup] gives a simplified polynomial check, logUp [habock2022multivariate] reports cheaper batched lookups, and Lasso [setty2023unlocking] and Jolt [arun2023jolt] support very large structured tables. zkLLM [sun2024zkllm] applies its parallel lookup, tlookup, to non-arithmetic tensor operations and reports no asymptotic overhead. (3) Polynomial and sumcheck methods: zkCNN [liu2021zkcnn] proves convolutions with linear prover time, and ZKML [chen2024zkml] compiles models to halo2 gadgets that handle non-linear operations.

**Lookup versus polynomial trade-off.** Lookup arguments make prover cost depend mainly on the number of lookups, and in the best schemes only weakly on table size. A lookup-based exp or sigmoid therefore costs about the same regardless of the approximation quality, and accuracy is set by table resolution. Polynomial approximation with range reduction instead adds constraints and multiplicative depth in proportion to the degree and the number of reduction steps. In a fixed-depth circuit this raises both constraint count and proof time. MPC work shows the same split: SiRnn [rathee2021sirnn] uses lookup tables for math functions and reports up to 423x less communication than generic protocols, whereas SecureML [mohassel2017secureml] replaces sigmoid and softmax with polynomials. CrypTFlow2 [rathee2020cryptflow2] adds specialised comparison and division protocols, which serve the range-reduction step in both settings.

**Proof system.** Groth16 [groth2016size] gives 3-element proofs but needs a circuit-specific setup, which suits the fixed Circom circuits [bellesmunoz2023circom]. PLONK [gabizon2019plonk] has a universal setup and a faster prover, which is the basis for the Noir/UltraHonk side. Our comparison should keep the proof system fixed when comparing the three methods.

**Gaps.** None of the retrieved sources compares exp, ln, sqrt or sigmoid approximation error against lookup-table cost inside one proof system. The trade-off stated above is an inference from the lookup and proof-system papers, so it needs measurement in our own circuits. Implementation risk is separate: Chaliasos et al. [chaliasos2024sok] catalogue 141 real SNARK vulnerabilities, and zk-bench [ernstberger2024zkbench] shows that tool choice shifts performance by tens of percent.

## 3. BibTeX (verified entries)

Entries with a DOI were retrieved from Crossref. The others were assembled from fields on the publisher or ePrint page, so check the pages before citing.

```bibtex
@inproceedings{garg2022succinct,
  title={Succinct Zero Knowledge for Floating Point Computations},
  author={Garg, Sanjam and Jain, Abhishek and Jin, Zhengzhong and Zhang, Yinuo},
  booktitle={Proceedings of the 2022 ACM SIGSAC Conference on Computer and Communications Security},
  series={CCS '22},
  pages={1203--1216},
  year={2022},
  publisher={ACM},
  doi={10.1145/3548606.3560653}
}

@inproceedings{liu2021zkcnn,
  title={zkCNN: Zero Knowledge Proofs for Convolutional Neural Network Predictions and Accuracy},
  author={Liu, Tianyi and Xie, Xiang and Zhang, Yupeng},
  booktitle={Proceedings of the 2021 ACM SIGSAC Conference on Computer and Communications Security},
  series={CCS '21},
  pages={2968--2985},
  year={2021},
  publisher={ACM},
  doi={10.1145/3460120.3485379}
}

@inproceedings{chen2024zkml,
  title={ZKML: An Optimizing System for ML Inference in Zero-Knowledge Proofs},
  author={Chen, Bing-Jyue and Waiwitlikhit, Suppakit and Stoica, Ion and Kang, Daniel},
  booktitle={Proceedings of the Nineteenth European Conference on Computer Systems},
  series={EuroSys '24},
  pages={560--574},
  year={2024},
  publisher={ACM},
  doi={10.1145/3627703.3650088}
}

@inproceedings{sun2024zkllm,
  title={zkLLM: Zero Knowledge Proofs for Large Language Models},
  author={Sun, Haochen and Li, Jason and Zhang, Hongyang},
  booktitle={Proceedings of the 2024 on ACM SIGSAC Conference on Computer and Communications Security},
  series={CCS '24},
  pages={4405--4419},
  year={2024},
  publisher={ACM},
  doi={10.1145/3658644.3670334}
}

@misc{kang2022scaling,
  title={Scaling up Trustless DNN Inference with Zero-Knowledge Proofs},
  author={Kang, Daniel and Hashimoto, Tatsunori and Stoica, Ion and Sun, Yi},
  year={2022},
  eprint={2210.08674},
  archivePrefix={arXiv},
  primaryClass={cs.CR},
  note={arXiv preprint; no venue stated on the arXiv page}
}

@inproceedings{weng2021mystique,
  title={Mystique: Efficient Conversions for Zero-Knowledge Proofs with Applications to Machine Learning},
  author={Weng, Chenkai and Yang, Kang and Xie, Xiang and Katz, Jonathan and Wang, Xiao},
  booktitle={30th USENIX Security Symposium (USENIX Security 21)},
  pages={501--518},
  year={2021},
  publisher={USENIX Association}
}

@article{bellesmunoz2023circom,
  title={Circom: A Circuit Description Language for Building Zero-Knowledge Applications},
  author={Bell{\'e}s-Mu{\~n}oz, Marta and Isabel, Miguel and Mu{\~n}oz-Tapia, Jose Luis and Rubio, Albert and Baylina, Jordi},
  journal={IEEE Transactions on Dependable and Secure Computing},
  volume={20},
  number={6},
  pages={4733--4751},
  year={2023},
  publisher={IEEE},
  doi={10.1109/tdsc.2022.3232813}
}

@inproceedings{rathee2021sirnn,
  title={SiRnn: A Math Library for Secure RNN Inference},
  author={Rathee, Deevashwer and Rathee, Mayank and Kiran Goli, Rahul Kranti and Gupta, Divya and Sharma, Rahul and Chandran, Nishanth and Rastogi, Aseem},
  booktitle={2021 IEEE Symposium on Security and Privacy (SP)},
  pages={1003--1020},
  year={2021},
  publisher={IEEE},
  doi={10.1109/sp40001.2021.00086}
}

@inproceedings{rathee2020cryptflow2,
  title={CrypTFlow2: Practical 2-Party Secure Inference},
  author={Rathee, Deevashwer and Rathee, Mayank and Kumar, Nishant and Chandran, Nishanth and Gupta, Divya and Rastogi, Aseem and Sharma, Rahul},
  booktitle={Proceedings of the 2020 ACM SIGSAC Conference on Computer and Communications Security},
  series={CCS '20},
  pages={325--342},
  year={2020},
  publisher={ACM},
  doi={10.1145/3372297.3417274}
}

@inproceedings{mohassel2017secureml,
  title={SecureML: A System for Scalable Privacy-Preserving Machine Learning},
  author={Mohassel, Payman and Zhang, Yupeng},
  booktitle={2017 IEEE Symposium on Security and Privacy (SP)},
  pages={19--38},
  year={2017},
  publisher={IEEE},
  doi={10.1109/SP.2017.12}
}

@inproceedings{zapico2022caulk,
  title={Caulk: Lookup Arguments in Sublinear Time},
  author={Zapico, Arantxa and Buterin, Vitalik and Khovratovich, Dmitry and Maller, Mary and Nitulescu, Anca and Simkin, Mark},
  booktitle={Proceedings of the 2022 ACM SIGSAC Conference on Computer and Communications Security},
  series={CCS '22},
  pages={3121--3134},
  year={2022},
  publisher={ACM},
  doi={10.1145/3548606.3560646}
}

@misc{gabizon2019plonk,
  title={PLONK: Permutations over Lagrange-bases for Oecumenical Noninteractive arguments of Knowledge},
  author={Gabizon, Ariel and Williamson, Zachary J. and Ciobotaru, Oana},
  year={2019},
  howpublished={Cryptology ePrint Archive, Paper 2019/953},
  url={https://eprint.iacr.org/2019/953}
}

@inproceedings{groth2016size,
  title={On the Size of Pairing-Based Non-interactive Arguments},
  author={Groth, Jens},
  booktitle={Advances in Cryptology -- EUROCRYPT 2016},
  pages={305--326},
  year={2016},
  publisher={Springer},
  doi={10.1007/978-3-662-49896-5_11}
}

@misc{gabizon2020plookup,
  title={plookup: A simplified polynomial protocol for lookup tables},
  author={Gabizon, Ariel and Williamson, Zachary J.},
  year={2020},
  howpublished={Cryptology ePrint Archive, Paper 2020/315},
  url={https://eprint.iacr.org/2020/315}
}

@misc{eagen2022cq,
  title={cq: Cached quotients for fast lookups},
  author={Eagen, Liam and Fiore, Dario and Gabizon, Ariel},
  year={2022},
  howpublished={Cryptology ePrint Archive, Paper 2022/1763},
  url={https://eprint.iacr.org/2022/1763}
}

@misc{habock2022multivariate,
  title={Multivariate lookups based on logarithmic derivatives},
  author={H{\"a}b{\"o}ck, Ulrich},
  year={2022},
  howpublished={Cryptology ePrint Archive, Paper 2022/1530},
  url={https://eprint.iacr.org/2022/1530}
}

@misc{setty2023unlocking,
  title={Unlocking the lookup singularity with Lasso},
  author={Setty, Srinath and Thaler, Justin and Wahby, Riad},
  year={2023},
  howpublished={Cryptology ePrint Archive, Paper 2023/1216},
  url={https://eprint.iacr.org/2023/1216}
}

@misc{arun2023jolt,
  title={Jolt: SNARKs for Virtual Machines via Lookups},
  author={Arun, Arasu and Setty, Srinath and Thaler, Justin},
  year={2023},
  howpublished={Cryptology ePrint Archive, Paper 2023/1217},
  url={https://eprint.iacr.org/2023/1217}
}

@inproceedings{chaliasos2024sok,
  title={SoK: What Don't We Know? Understanding Security Vulnerabilities in SNARKs},
  author={Chaliasos, Stefanos and Ernstberger, Jens and Theodore, David and Wong, David and Jahanara, Mohammad and Livshits, Benjamin},
  booktitle={33rd USENIX Security Symposium (USENIX Security 24)},
  pages={3855--3872},
  year={2024},
  publisher={USENIX Association}
}

@inbook{ernstberger2024zkbench,
  title={zk-Bench: A Toolset for Comparative Evaluation and Performance Benchmarking of SNARKs},
  author={Ernstberger, Jens and Chaliasos, Stefanos and Kadianakis, George and Steinhorst, Sebastian and Jovanovic, Philipp and Gervais, Arthur and Livshits, Benjamin and Orr{\`u}, Michele},
  booktitle={Security and Cryptography for Networks},
  pages={46--72},
  year={2024},
  publisher={Springer Nature Switzerland},
  doi={10.1007/978-3-031-71070-4_3}
}
```

## 4. Unverified

- ZEN (Feng et al., zero-knowledge proofs for neural networks): not searched, so not verified and not included.
- A specific "secure and efficient sigmoid" MPC paper: no matching paper was found. SecureML [mohassel2017secureml] covers the polynomial sigmoid approach, so that stands in.
- Abstracts: publisher pages (ACM, IEEE, Springer) returned 403 to WebFetch and curl. The Garg, zkCNN, CrypTFlow2, Caulk, SiRnn and ZKML abstracts come from preprints, indexed summaries or search snippets, not from the publisher page. Treat their numeric claims as the authors' reported values.
- Kang et al. (2022): the arXiv page gives no venue. Do not cite it as a peer-reviewed publication.
- chen2024zkml: the abstract comes from a search summary of the authors' copy, not the full text.

Verified entries in the BibTeX block: 20.
