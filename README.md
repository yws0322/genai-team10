<div align="center">

# 🎬 PaperMotion

### Helping Researchers Communicate Paper Contributions through AI-Guided Animated Teasers

**Team 10 B.M.S.** · Yoojin Oh · Yeonwoo Seo · Taehoon Lee · Shayan Baghayi-Nejad · KAIST

[▶️ System demo](assets/demo/papermotion-system-demo.mp4) · [🎞️ Claude vs. PaperMotion examples](#examples-claude-vs-papermotion)

<a href="assets/results/sparse-coding/papermotion.mp4"><img src="assets/results/teaser.gif" width="85%" alt="PaperMotion teaser (4x speed preview, click for the full video)"></a>

<sub>Teaser exported by PaperMotion, 4× speed preview. Click for the full video.</sub>

</div>

---

## What is PaperMotion?

PaperMotion turns a research paper into a short animated teaser video. Instead of generating the video end-to-end, it splits the job into small steps, so the researcher stays in control.

- **Contribution-aware story:** the author picks the key contributions, and each one becomes a scene.
- **Animated methods:** the paper's own figures are rebuilt from their vector parts and drawn step by step.
- **Scene-level editing:** revise or regenerate one scene without touching the rest.
- **Author verification:** every claim links to a quoted passage and page number from the paper.

## How it works

`Upload` → `Contributions` → `Plan & Generate` → `Review` → `Export`

1. **Upload:** upload the paper PDF and choose the style, length, audience and narration.
2. **Contributions:** review the extracted contributions and their quotations, then edit, add or remove them.
3. **Plan & Generate:** each contribution becomes its own clip, which can be edited or regenerated on its own.
4. **Review:** watch the full teaser next to each clip and its supporting quotation.
5. **Export:** render the final MP4 with optional narration, captions and a LinkedIn post.

## Examples: Claude vs. PaperMotion

The same paper, about 60 seconds each. Left: a teaser made by prompting Claude directly. Right: a teaser exported by PaperMotion.

| Paper | Made | Claude baseline | PaperMotion |
|---|---|---|---|
| Learning reusable actions from demonstrations via sparse coding | Qualitative comparison | [▶️ Video](assets/results/sparse-coding/claude-baseline.mp4) | [▶️ Video](assets/results/sparse-coding/papermotion.mp4) |
| Adjoint Guidance Flow (AGF) | During the user study | [▶️ Video](assets/results/agf/claude-baseline.mp4) | [▶️ Video](assets/results/agf/papermotion.mp4) |
| LEGO-OPD | During the user study | [▶️ Video](assets/results/lego-opd/claude-baseline.mp4) | [▶️ Video](assets/results/lego-opd/papermotion.mp4) |

## Additional PaperMotion exports

- [DDIM](assets/results/ddim/papermotion.mp4) includes an animated method overview and a walkthrough of Equation (12).
- [Tiny Recursive Model](assets/results/trm/papermotion.mp4) uses the generated storyboard with default figure motion after figure choreography failed validation.

## Run PaperMotion locally

See the [setup instructions](papermotion/README.md) for the survey app source, local demo, and optional Claude configuration.

## Results

In a user study with 9 researchers who each made a teaser for their own paper, PaperMotion was compared with a general-purpose assistant (ChatGPT or Claude):

- Overall rating: **6.3 vs. 4.1** (p = .004)
- **8 of 9** said PaperMotion made the better teaser
- Mental demand and frustration both dropped from **4 to 1**
