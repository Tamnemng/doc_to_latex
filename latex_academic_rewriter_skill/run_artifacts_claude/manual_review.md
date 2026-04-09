# Manual Review Artifact

**Source:** `main.tex` (Vietnamese thesis, ~3900 lines)
**Output:** `paper_ieee.tex` (IEEE conference paper)
**Pipeline:** Claude multi-agent (Planner, Writer, Cleaner, Math, Figure/Table, Reviewer, Finalizer)
**Date:** 2026-04-09

---

## Summary

The thesis "Skeleton-Guided Spatiotemporal Feature Learning for Action Recognition" (TAM-GCM) was rewritten from a Vietnamese undergraduate thesis format into an English IEEE conference paper. The original document contained ~82K tokens across 14 sections including thesis-specific front matter, detailed data processing pipelines, and extensive per-class analyses.

## Sections Dropped (Thesis-Only Front Matter)

| Original Section | Reason |
|---|---|
| LỜI CẢM ƠN (Acknowledgment) | Condensed to 2-sentence IEEE acknowledgment |
| LỜI CAM ĐOAN (Declaration) | Thesis-only; not applicable to IEEE |
| MỤC LỤC (Table of Contents) | Auto-generated in IEEE; dropped |
| DANH MỤC CÁC TỪ VIẾT TẮT (Abbreviations) | Not standard for IEEE conference |
| DANH MỤC BẢNG BIỂU (List of Tables) | Dropped |
| DANH MỤC HÌNH ẢNH (List of Figures) | Dropped |

## Section Mapping

| Original | IEEE Section | Treatment |
|---|---|---|
| MỞ ĐẦU | I. Introduction | Translated, condensed, added 3 contributions |
| TỔNG QUAN TÌNH HÌNH NGHIÊN CỨU | II. Related Work | Three subsections: RGB, Skeleton, Multi-modal |
| CƠ SỞ LÝ THUYẾT | Merged into III (background in method) | Heavily condensed |
| XỬ LÝ DỮ LIỆU | IV.A Datasets + IV.B Implementation | Dataset descriptions kept; preprocessing condensed |
| PHƯƠNG PHÁP ĐỀ XUẤT TAM-GCM | III. Proposed Method | Core content preserved with all equations |
| THỰC NGHIỆM VÀ ĐÁNH GIÁ | IV. Experiments | Deduplicated tables, kept key results |
| KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN | V. Conclusion | Condensed, added limitations and future work |

## Preservation Checklist

- [x] All 37 equations preserved with proper numbering
- [x] All key experimental results preserved (NW-UCLA 95.69%, NTU X-Sub 95.08%, X-View 96.91%)
- [x] Image paths maintained (`images/media/imageN.png`)
- [x] 8 figures retained (architecture, OGC, Skeleton Grid, cross-attention, confidence gate, fusion point, per-class chart, GradCAM)
- [x] 7 tables retained (architecture comparison, gate rules, OGC ablation, NW-UCLA comparison, NTU comparison, per-class improvements)
- [x] Citation keys mapped to `\bibitem{refN}` format
- [x] Technical meaning verified against source

## Items Requiring Manual Attention

### HIGH PRIORITY

1. **Incomplete bibliography entries**: Several references from the original thesis use abbreviated author names (e.g., "B. et al." without full first author name). These need to be completed with full author lists:
   - ref1 (Vision-based HAR survey, 2020)
   - ref2 (HAR application review, 2025)
   - ref3 (Gait recognition survey, 2019)
   - ref4 (RTMPose, 2023)
   - ref14 (C3D, Tran et al. 2015)

2. **Reference numbering**: The bibliography uses non-contiguous original thesis numbering as citation keys (ref1, ref2, ..., ref7, ref9, ...). LaTeX `thebibliography` numbers them sequentially in output, which is correct. However, if switching to BibTeX, keys should be updated.

3. **MMFF and SAM-Net citations**: Two methods in Table V (MMFF, SAM-Net) lack proper citation keys in the original thesis. Add proper references.

### MEDIUM PRIORITY

4. **Double-column figure sizing**: All `\includegraphics` use `width=\columnwidth`. Some figures (architecture diagrams) may benefit from `width=\textwidth` in a `figure*` environment for readability.

5. **Longtable to tabular conversion**: Original thesis used `longtable` for all tables. IEEE paper uses `table` + `tabular`. All conversions verified but visual formatting should be checked after compilation.

6. **ST-ROI reference**: The ST-ROI image construction method cites [7] but the original pipeline uses OpenPose [41] for keypoint detection. Consider adding OpenPose citation back.

### LOW PRIORITY

7. **Abstract length**: Current abstract is ~180 words. IEEE typically allows 150-250 words; within range but could be tightened.

8. **Equation cross-references**: Some equations are defined but not cross-referenced in text. Consider adding `(\ref{eq:...})` where helpful.

9. **NTU RGB+D 60 X-Sub per-class table**: Only X-View per-class results are included in Table VI. Consider adding X-Sub per-class table or merging.

## Figures Retained

| Fig. | File | Caption Topic |
|---|---|---|
| 1 | image9.png | Overall TAM-GCM architecture |
| 2 | image10.png | OGC block diagram |
| 3 | image11.png | Skeleton Grid construction |
| 4 | image12.png | Fusion injection point in ResNet-50 |
| 5 | image13.png | Cross-Modal Attention Gate |
| 6 | image15.png | Confidence gate architecture |
| 7 | image18.png | Per-class accuracy on NW-UCLA |
| 8 | image21.png | GradCAM visualization for writing |

## Figures Dropped (Thesis-Only)

- image1.png (NTU RGB+D similarity example - introductory)
- image2.png (Skeleton graph illustration - well-known)
- image3.png, image4.png (ResNet architecture - well-known)
- image5.png (ST-ROI example - referenced but not central)
- image6.jpeg, image7.png (Dataset samples - not needed for IEEE)
- image8.png (OpenPose to ST-ROI mapping - implementation detail)
- image14.png (Channel attention block - subsumed by Fig. 5)
- image16.png, image17.png (Confusion matrices - verbose)
- image19.png, image20.png (NTU per-class bar charts - verbose)
- image22-25.png (Additional GradCAM/analysis - space constraints)

## Reviewer Confidence

- **Technical accuracy**: High - all equations, results, and claims verified against source
- **Structural quality**: High - follows standard IEEE conference format
- **Language quality**: High - formal academic English, no Vietnamese remnants
- **Completeness**: Medium - some detailed preprocessing and per-class analyses omitted for space; referenced in text where relevant
