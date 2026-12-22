from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Preferences(Strict):
    title: str = Field('', max_length=180)
    duration: Literal[30, 60, 90] = 60
    audience: Literal['AI researchers','Interdisciplinary researchers','General audience'] = 'AI researchers'
    style: Literal['Academic Minimal','Editorial','Dark Technical'] = 'Academic Minimal'
    narration: bool = False
    tone: Literal['Clear and measured','Conversational','Energetic'] = 'Clear and measured'
    provider: Literal['claude','local','qwen'] = 'claude'
    baseline: bool = False
    presentation: Literal['classic','guided'] = 'guided'

class Evidence(Strict):
    page: int = Field(ge=1,le=200)
    quote: str = Field('',max_length=1100)
    verified: bool = False
    boxes: list[list[float]] = Field(default_factory=list)

class Contribution(Strict):
    id: str
    title: str = Field(max_length=180)
    description: str = Field(max_length=900)
    source: Literal['author-stated','ai-inferred','extractive','user-added']
    category: Literal['method','finding','resource','problem'] = 'method'
    visualization: str = Field('',max_length=300)
    evidence: Evidence
    figures: list[str] = Field(default_factory=list,max_length=4)
    selected: bool = True
    approved: bool = False

Kinds = Literal['text','math','image','rectangle','circle','arrow','node','edge','matrix','particles','line','bar','scatter','heatmap','highlight']
Motions = Literal['fade','slide','scale','rotate','reveal','propagate','activate','flow','transition','highlight','compare','camera','mask']
Templates = Literal['problem','pipeline','architecture','comparison','results','process','figure','equation','title']

class Element(Strict):
    type: Kinds
    text: str = Field('',max_length=180)
    x: float = Field(ge=0,le=1)
    y: float = Field(ge=0,le=1)
    w: float = Field(.25,gt=0,le=1)
    h: float = Field(.15,gt=0,le=1)
    start: float = Field(0,ge=0,lt=1)
    motion: Motions = 'fade'
    tone: Literal['primary','muted','accent'] = 'primary'
    values: list[float] = Field(default_factory=list,max_length=36)
    source_quote: str = Field('',max_length=220)

class Animation(Strict):
    template: Templates = 'pipeline'
    elements: list[Element] = Field(default_factory=list,max_length=20)
    instructions: str = Field('',max_length=700)

class DiagramNode(Strict):
    id: str = Field(min_length=1,max_length=22)
    label: str = Field(min_length=1,max_length=30)
    visual: Literal['state','noise','latent','sample','skipped','operation']
    shape: Literal['rounded','pill','square'] = 'rounded'
    color: str | None = Field(None,pattern=r'^#[0-9A-Fa-f]{6}$')
    at: float = Field(ge=0,le=.85)

class DiagramLane(Strict):
    label: str = Field(min_length=1,max_length=58)
    nodes: list[DiagramNode] = Field(min_length=2,max_length=5)

class DiagramEdge(Strict):
    source: str
    target: str
    kind: Literal['forward','skip','dependency']
    label: str = Field('',max_length=40)
    color: str | None = Field(None,pattern=r'^#[0-9A-Fa-f]{6}$')
    at: float = Field(ge=0,le=.8)

class DiagramBeat(Strict):
    at: float = Field(ge=0,le=.84)
    text: str = Field(min_length=3,max_length=126)
    focus: list[str] = Field(default_factory=list,max_length=5)

class FigureDiagram(Strict):
    source_figure: str = Field(min_length=1,max_length=24)
    lanes: list[DiagramLane] = Field(min_length=1,max_length=2)
    edges: list[DiagramEdge] = Field(min_length=1,max_length=14)
    beats: list[DiagramBeat] = Field(min_length=2,max_length=4)

    @model_validator(mode='after')
    def graph_is_renderable(self):
        positions={}
        for row,lane in enumerate(self.lanes):
            for column,node in enumerate(lane.nodes):
                if node.id in positions:
                    raise ValueError('Figure diagram node IDs must be unique.')
                positions[node.id]=(row,column)
        for edge in self.edges:
            start=positions.get(edge.source)
            end=positions.get(edge.target)
            if start is None or end is None or start==end or start[0]!=end[0]:
                raise ValueError('Figure diagram arrows must link distinct nodes in the same lane.')
            if edge.kind in ('forward','skip') and start[1]>=end[1]:
                raise ValueError('Figure diagram flow arrows must run left to right.')
        for beat in self.beats:
            if any(node not in positions for node in beat.focus):
                raise ValueError('Figure diagram beats must highlight existing nodes.')
        if any(a.at>=b.at for a,b in zip(self.beats,self.beats[1:])):
            raise ValueError('Figure diagram beats must be in chronological order.')
        return self

class SceneFigureDiagram(Strict):
    scene_id: str
    diagram: FigureDiagram

class FigureDiagrams(Strict):
    scenes: list[SceneFigureDiagram] = Field(min_length=1,max_length=3)

class SlideBeat(Strict):
    at: float = Field(ge=0,le=.88)
    text: str = Field(min_length=3,max_length=150)
    region: tuple[float,float,float,float] | None = None
    rows: list[int] = Field(default_factory=list,max_length=6)

class SlideTable(Strict):
    columns: list[str] = Field(min_length=2,max_length=5)
    rows: list[list[str]] = Field(min_length=1,max_length=6)

    @model_validator(mode='after')
    def rectangular(self):
        if any(len(row)!=len(self.columns) for row in self.rows):
            raise ValueError('Each table row should have a cell for each column.')
        if any(len(cell)>72 for row in [self.columns,*self.rows] for cell in row):
            raise ValueError('Keep guided table cells short.')
        return self

class SlideGuide(Strict):
    beats: list[SlideBeat] = Field(default_factory=list,max_length=4)
    crop: tuple[float,float,float,float] | None = None
    table: SlideTable | None = None
    reveal_panels: bool = False

    @model_validator(mode='after')
    def valid_timing_and_geometry(self):
        if any(a.at>=b.at for a,b in zip(self.beats,self.beats[1:])):
            raise ValueError('Slide beats must be in chronological order.')
        for box in [self.crop,*(beat.region for beat in self.beats)]:
            if box and not (0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1):
                raise ValueError('Slide regions must be normalized rectangles.')
        if any(i<0 or not self.table or i>=len(self.table.rows) for beat in self.beats for i in beat.rows):
            raise ValueError('Slide beats must highlight table rows that exist.')
        if self.reveal_panels and (self.table or len(self.beats)<2 or any(beat.region is None for beat in self.beats)):
            raise ValueError('A panel sequence needs two to four timed image regions.')
        return self

class MotionAct(Strict):
    parts: list[int] = Field(min_length=1,max_length=6)
    caption: str = Field('',max_length=44)

class FigureMotion(Strict):
    """Order in which the parts of a decomposed figure come to life."""
    acts: list[MotionAct] = Field(min_length=1,max_length=6)

    @model_validator(mode='after')
    def parts_appear_once(self):
        parts=[p for act in self.acts for p in act.parts]
        if len(set(parts))!=len(parts) or min(parts)<0:
            raise ValueError('Each figure part should appear in one act.')
        return self

class FigureScenePlan(Strict):
    scene_id: str
    diagram: FigureDiagram | None
    motion: FigureMotion | None

    @model_validator(mode='after')
    def valid_plan(self):
        if (self.diagram is None)==(self.motion is None):
            raise ValueError('Return one diagram or one figure motion per scene.')
        return self

class FigureScenePlans(Strict):
    scenes: list[FigureScenePlan] = Field(min_length=1,max_length=3)

class FormulaTerm(Strict):
    latex: str = Field(min_length=1,max_length=500)
    label: str = Field(min_length=1,max_length=80)
    explanation: str = Field(min_length=1,max_length=220)

class KeyFormula(Strict):
    page: int = Field(ge=1,le=200)
    number: str = Field(max_length=16)
    evidence: str = Field(min_length=12,max_length=600)
    lhs: str = Field(min_length=1,max_length=250)
    terms: list[FormulaTerm] = Field(min_length=1,max_length=4)

class Scene(Strict):
    id: str
    title: str = Field(max_length=160)
    contribution_ids: list[str] = Field(default_factory=list,max_length=10)
    narration: str = Field('',max_length=1100)
    text: str = Field('',max_length=260)
    duration: float = Field(ge=2,le=30)
    figure: str | None = None
    style: Literal['Academic Minimal','Editorial','Dark Technical'] | None = None
    backend: Literal['science','wan','hybrid'] = 'science'
    animation: Animation = Field(default_factory=Animation)
    prompt: str = Field('',max_length=900)
    seed: int = Field(42,ge=0,le=2**31-1)
    frames: int = Field(49,ge=9,le=121)
    steps: int = Field(24,ge=4,le=60)
    size: Literal['1280*704','704*1280'] = '1280*704'
    formula: KeyFormula | None = None
    diagram: FigureDiagram | None = None
    guide: SlideGuide | None = None
    motion: FigureMotion | None = None
    # Text of a guided scene. **Double asterisks** mark the emphasized words.
    subtitle: str = Field('',max_length=160)
    takeaway: str = Field('',max_length=240)
    statement: str = Field('',max_length=180)
    tag: str = Field('',max_length=24)

class ContributionDraft(Strict):
    title: str
    description: str
    source: Literal['author-stated','ai-inferred']
    category: Literal['method','finding','resource','problem']
    visualization: str
    page: int
    quote: str
    anchor_page: int
    anchor_quote: str
    figures: list[str]

class Contributions(Strict):
    items: list[ContributionDraft]

class SceneDraft(Strict):
    title: str
    contribution_ids: list[str]
    narration: str
    text: str
    duration: float
    figure: str | None
    backend: Literal['science','wan','hybrid']
    animation: Animation
    prompt: str
    subtitle: str = ''
    takeaway: str = ''
    statement: str = ''
    tag: str = ''

class Storyboard(Strict):
    scenes: list[SceneDraft]

class Social(Strict):
    post: str = Field(max_length=3600)
    summary: str = Field(max_length=900)
    hashtags: list[str] = Field(max_length=10)

class Edit(Strict):
    revision: int
    prefs: Preferences
    contributions: list[Contribution] = Field(max_length=30)
    scenes: list[Scene] = Field(max_length=32)
    social: Social | None = None

class Action(Strict):
    action: Literal['fit_duration','extract','more','storyboard','animate_figure','contribution_layout','baseline','baseline_revision','revise','render','generate_all','export','social','consistency','narrate','auto_video']
    scene: str | None = None
    scene_ids: list[str] = Field(default_factory=list,max_length=3)
    prompt: str = Field('',max_length=1500)

class Interaction(Strict):
    event: Literal['stage','accept','reorder','revision','export_accept','scene_backend']
    stage: int = Field(ge=0,le=4)
    elapsed_ms: int = Field(0,ge=0,le=86400000)
    detail: str = Field('',max_length=300)
