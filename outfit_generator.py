"""Complete-outfit generator behind POST /api/generate/complete-outfit.

This is the generator the endpoint used before May 2025 (commit ea7a856). The
May 22 rewrite of api.py dropped it, and a later commit put a fixed placeholder
outfit in its place, so the endpoint stopped producing dresses, legwear or
seasonal materials. The logic here is that original generator, with three
changes so its answers agree with its own tables:

- every material it reports for a season is one MATERIAL_COMBINATIONS lists for
  that season, and tops and bottoms only use the materials SEASONAL_ITEM_MATERIALS
  allows for that item;
- an unknown season raises MaterialSelectionError instead of falling back to
  cotton;
- the reported formality_level is never below what the chosen style implies,
  so a wedding outfit is never reported as formality 3.
"""
from typing import Dict, List, Optional
import random

from pydantic import BaseModel, Field

from material_specs import MaterialSpecifications
from measurement_utils import SpecialRequirement


class OutfitGenerationError(Exception):
    """Raised when an outfit can't be generated."""


class MaterialSelectionError(Exception):
    """Raised when no materials can be chosen for the request."""


class OutfitUserProfile(BaseModel):
    height: float
    weight: float
    bust: float
    underbust: Optional[float] = None
    cup_size: Optional[str] = None
    waist: float
    hips: float
    shoulder_width: Optional[float] = None
    arm_length: Optional[float] = None
    inseam: float
    shoe_size: float
    age: Optional[int] = None
    body_type: Optional[str] = None
    special_requirement: Optional[str] = None
    measurement_system: str = "metric"
    comfort_level: int = Field(..., ge=1, le=10)
    style_preferences: List[str] = Field(default_factory=list)
    color_preferences: List[str] = Field(default_factory=list)
    fit_preferences: List[str] = Field(default_factory=list)


class OutfitEventContext(BaseModel):
    event_type: str
    formality_level: int = Field(..., ge=1, le=10)
    season: str
    weather_conditions: List[str] = Field(default_factory=list)
    time_of_day: Optional[str] = None
    location: Optional[str] = None
    duration: Optional[int] = None
    activity_level: Optional[int] = None


class CompleteOutfitRequest(BaseModel):
    user_profile: OutfitUserProfile
    event_context: OutfitEventContext


class OutfitItem(BaseModel):
    type: str
    color: str
    material: str
    fit: str
    style: str


class LegwearItem(BaseModel):
    type: str  # stockings, leggings, fishnets, tights, shorts
    color: str
    material: str
    opacity: Optional[str] = None  # sheer, opaque, semi-opaque
    pattern: Optional[str] = None  # diamond, hexagonal


class DressItem(BaseModel):
    type: str  # always "dress"
    color: str
    material: str
    fit: str
    style: str
    length: str
    neckline: Optional[str] = None
    sleeve_type: Optional[str] = None


class ShoeDetails(BaseModel):
    type: str
    heel_height: str
    closure: str
    toe: str
    style: str
    material: Optional[str] = None


class CompleteOutfit(BaseModel):
    style_preferences: List[str]
    color_preferences: List[str]
    materials: List[str]
    suitability: str = "appropriate"
    occasion: str
    season: str
    formality_level: int
    comfort_level: int
    top: Optional[OutfitItem] = None
    bottom: Optional[OutfitItem] = None
    dress: Optional[DressItem] = None
    legwear: Optional[LegwearItem] = None
    shoes: ShoeDetails


STYLE_INSPIRATIONS = {
    'casual': {
        'tops': ['relaxed t-shirt', 'flowy blouse', 'soft sweater', 'casual tank', 'oversized shirt'],
        'bottoms': ['relaxed jeans', 'casual chinos', 'flowy shorts', 'comfortable skirt', 'soft leggings'],
    },
    'business': {
        'tops': ['button-down shirt', 'professional blouse', 'tailored blazer', 'business sweater', 'structured top'],
        'bottoms': ['dress pants', 'pencil skirt', 'tailored trousers', 'knee-length skirt', 'business slacks'],
    },
    'formal': {
        'tops': ['elegant blouse', 'structured shirt', 'silk top', 'formal blouse', 'sophisticated top'],
        'bottoms': ['tailored pants', 'structured skirt', 'formal trousers', 'elegant skirt', 'sophisticated pants'],
    },
}

SHOE_TYPES = {
    'flats': {
        'types': ['ballet flats', 'loafers', 'mules', 'espadrilles', 'driving shoes'],
        'heel_height': ['flat'],
        'closure': ['slip-on', 'elastic', 'buckle'],
        'toe': ['closed', 'peep-toe'],
        'style': ['casual', 'business', 'semi-formal'],
    },
    'sandals': {
        'types': ['strappy sandals', 'gladiator sandals', 'slide sandals', 'wedge sandals', 'platform sandals'],
        'heel_height': ['flat', 'low', 'medium', 'high'],
        'closure': ['strappy', 'slip-on', 'buckle'],
        'toe': ['open', 'peep-toe'],
        'style': ['casual', 'semi-formal', 'formal'],
    },
    'heels': {
        'types': ['pumps', 'stilettos', 'block heels', 'kitten heels', 'platform heels'],
        'heel_height': ['low', 'medium', 'high'],
        'closure': ['slip-on', 'strappy', 'buckle'],
        'toe': ['closed', 'peep-toe', 'open'],
        'style': ['business', 'semi-formal', 'formal'],
    },
    'wedges': {
        'types': ['wedge sandals', 'wedge espadrilles', 'wedge pumps', 'wedge boots'],
        'heel_height': ['low', 'medium', 'high'],
        'closure': ['strappy', 'slip-on', 'buckle'],
        'toe': ['open', 'peep-toe', 'closed'],
        'style': ['casual', 'business', 'semi-formal'],
    },
    'boots': {
        'types': ['ankle boots', 'knee-high boots', 'riding boots', 'chelsea boots'],
        'heel_height': ['flat', 'low', 'medium'],
        'closure': ['zipper', 'lace-up', 'slip-on'],
        'toe': ['closed'],
        'style': ['casual', 'business', 'semi-formal'],
    },
}

# Seasonal weighting of materials. A material is seasonal for a season when it
# is listed here for it.
MATERIAL_COMBINATIONS = {
    'summer': {
        'cotton': 0.9, 'linen': 0.9, 'silk': 0.8, 'light': 0.9, 'bamboo': 0.8,
        'modal': 0.8, 'synthetic': 0.3, 'wool': 0.1, 'cashmere': 0.1,
        'velvet': 0.1, 'fleece': 0.1,
    },
    'winter': {
        'wool': 0.9, 'cashmere': 0.9, 'fleece': 0.9, 'velvet': 0.8, 'cotton': 0.6,
        'silk': 0.5, 'synthetic': 0.7, 'linen': 0.2, 'light': 0.1, 'bamboo': 0.3,
        'modal': 0.3,
    },
    'spring': {
        'cotton': 0.8, 'linen': 0.8, 'silk': 0.8, 'light': 0.7, 'synthetic': 0.5,
        'wool': 0.4, 'bamboo': 0.6, 'modal': 0.6,
    },
    'fall': {
        'wool': 0.8, 'cotton': 0.7, 'silk': 0.7, 'synthetic': 0.6, 'linen': 0.4,
        'light': 0.3, 'bamboo': 0.4, 'modal': 0.4,
    },
}

# Which seasonal materials suit tops and bottoms in each season.
SEASONAL_ITEM_MATERIALS = {
    'summer': {
        'top': ['cotton', 'linen', 'silk', 'light', 'bamboo', 'modal', 'synthetic'],
        'bottom': ['cotton', 'linen', 'light', 'bamboo', 'modal', 'synthetic'],
    },
    'winter': {
        'top': ['wool', 'cashmere', 'fleece', 'velvet', 'cotton', 'silk', 'synthetic'],
        'bottom': ['wool', 'cashmere', 'fleece', 'velvet', 'cotton', 'synthetic'],
    },
    'spring': {
        'top': ['cotton', 'linen', 'silk', 'light', 'synthetic', 'bamboo', 'modal'],
        'bottom': ['cotton', 'linen', 'light', 'synthetic', 'bamboo', 'modal'],
    },
    'fall': {
        'top': ['wool', 'cotton', 'silk', 'synthetic', 'linen', 'light', 'bamboo', 'modal'],
        'bottom': ['wool', 'cotton', 'silk', 'synthetic', 'linen', 'light', 'bamboo', 'modal'],
    },
}

LEGWEAR_TYPES = {
    'stockings': {
        'seasons': ['winter', 'fall'],
        'formality': ['formal', 'business'],
        'materials': ['nylon', 'silk', 'cotton'],
    },
    'leggings': {
        'seasons': ['winter', 'fall', 'spring'],
        'formality': ['casual', 'business'],
        'materials': ['cotton', 'spandex', 'polyester'],
    },
    'fishnets': {
        'seasons': ['summer', 'spring'],
        'formality': ['party', 'casual'],
        'materials': ['nylon'],
    },
    'tights': {
        'seasons': ['winter', 'fall'],
        'formality': ['casual', 'business'],
        'materials': ['nylon', 'cotton', 'wool'],
    },
    'shorts': {
        'seasons': ['summer', 'spring'],
        'formality': ['casual'],
        'materials': ['cotton', 'denim', 'linen'],
    },
    'none': {
        'seasons': ['summer'],
        'formality': ['casual', 'party'],
        'materials': [],
    },
}

DRESS_STYLES = {
    'casual': {
        'lengths': ['mini', 'midi'],
        'necklines': ['round', 'v-neck'],
        'sleeve_types': ['sleeveless', 'short-sleeve'],
    },
    'business': {
        'lengths': ['midi', 'knee-length'],
        'necklines': ['v-neck', 'round', 'collared'],
        'sleeve_types': ['short-sleeve', 'long-sleeve'],
    },
    'formal': {
        'lengths': ['midi', 'maxi'],
        'necklines': ['v-neck', 'sweetheart', 'halter'],
        'sleeve_types': ['sleeveless', 'short-sleeve', 'long-sleeve'],
    },
    'party': {
        'lengths': ['mini', 'midi'],
        'necklines': ['v-neck', 'sweetheart', 'halter'],
        'sleeve_types': ['sleeveless', 'short-sleeve'],
    },
}

# Lowest formality level each style implies.
STYLE_MIN_FORMALITY = {'casual': 1, 'party': 3, 'business': 4, 'formal': 7}

_specs = MaterialSpecifications()


def get_style_context(event_context: OutfitEventContext) -> str:
    """Map the event to a style: formal, business, party or casual."""
    event_type = event_context.event_type.lower()
    if event_type in ['wedding', 'gala', 'black tie']:
        return 'formal'
    if event_type in ['business', 'meeting', 'interview']:
        return 'business'
    if event_type in ['party', 'cocktail']:
        return 'party'
    if event_context.formality_level >= 7:
        return 'formal'
    if event_context.formality_level >= 4:
        return 'business'
    return 'casual'


def _season(event_context: OutfitEventContext) -> str:
    season = event_context.season.lower()
    if season not in MATERIAL_COMBINATIONS:
        raise MaterialSelectionError(
            f"Unknown season '{event_context.season}'. Use one of: {', '.join(MATERIAL_COMBINATIONS)}"
        )
    return season


def get_material_context(event_context: OutfitEventContext) -> List[str]:
    """Materials that suit both the season and the event's style."""
    season = _season(event_context)
    seasonal = MATERIAL_COMBINATIONS[season]
    style = get_style_context(event_context)
    materials = [m for m in _specs.recommend_materials(season, style) if m in seasonal]
    if not materials:
        materials = [m for m in _specs.get_materials_for_season(season) if m in seasonal]
    if not materials:
        materials = [m for m, weight in sorted(seasonal.items(), key=lambda kv: -kv[1]) if weight >= 0.7]
    return materials


def get_appropriate_shoe_type(event_context: OutfitEventContext, user_profile: OutfitUserProfile) -> ShoeDetails:
    style_context = get_style_context(event_context)
    appropriate_types = [t for t, d in SHOE_TYPES.items() if style_context in d['style']]
    if not appropriate_types:
        # 'party' has no shoe style of its own; it dresses like semi-formal.
        appropriate_types = [t for t, d in SHOE_TYPES.items() if 'semi-formal' in d['style']]
    shoe_details = SHOE_TYPES[random.choice(appropriate_types)]

    if user_profile.special_requirement in (SpecialRequirement.PREGNANT.value, "PREGNANT"):
        heel_height = 'flat'
    elif user_profile.comfort_level < 3:
        heel_height = random.choice(['flat', 'low'])
    else:
        heel_height = random.choice(shoe_details['heel_height'])

    seasonal_materials = [m for m in ['leather', 'suede', 'canvas', 'mesh', 'synthetic']
                          if m in _specs.get_materials_for_season(_season(event_context))]
    return ShoeDetails(
        type=random.choice(shoe_details['types']),
        heel_height=heel_height,
        closure=random.choice(shoe_details['closure']),
        toe=random.choice(shoe_details['toe']),
        style=random.choice(shoe_details['style']),
        material=random.choice(seasonal_materials or ['synthetic']),
    )


def generate_outfit_item(item_type: str, request: CompleteOutfitRequest, available_materials: List[str]) -> OutfitItem:
    """Generate a top or bottom whose material suits the item and the season."""
    style_context = get_style_context(request.event_context)
    season = _season(request.event_context)
    inspirations = STYLE_INSPIRATIONS.get(style_context, STYLE_INSPIRATIONS['casual'])
    available_styles = inspirations[f'{item_type}s']
    preferred_styles = [s for s in available_styles if s in request.user_profile.style_preferences]
    selected_style = random.choice(preferred_styles or available_styles)

    profile = request.user_profile
    selected_color = random.choice(profile.color_preferences) if profile.color_preferences else 'neutral'
    selected_fit = random.choice(profile.fit_preferences) if profile.fit_preferences else 'regular'

    item_materials = SEASONAL_ITEM_MATERIALS[season][item_type]
    candidates = [m for m in available_materials if m in item_materials]
    if not candidates:
        formality_materials = set(_specs.get_materials_for_formality(style_context))
        candidates = [m for m in item_materials if m in formality_materials] or item_materials
    return OutfitItem(type=item_type, color=selected_color, material=random.choice(candidates),
                      fit=selected_fit, style=selected_style)


def get_appropriate_legwear(event_context: OutfitEventContext, user_profile: OutfitUserProfile) -> Optional[LegwearItem]:
    season = _season(event_context)
    formality = get_style_context(event_context)
    available_types = [name for name, d in LEGWEAR_TYPES.items()
                       if season in d['seasons'] and formality in d['formality']]
    if not available_types:
        return None
    selected_type = random.choice(available_types)
    if selected_type == 'none':
        return None
    legwear = LegwearItem(
        type=selected_type,
        color=random.choice(user_profile.color_preferences) if user_profile.color_preferences else 'black',
        material=random.choice(LEGWEAR_TYPES[selected_type]['materials']),
    )
    if selected_type in ['stockings', 'tights']:
        legwear.opacity = random.choice(['sheer', 'opaque', 'semi-opaque'])
    if selected_type == 'fishnets':
        legwear.pattern = random.choice(['diamond', 'hexagonal'])
    return legwear


def get_appropriate_dress(event_context: OutfitEventContext, user_profile: OutfitUserProfile,
                          available_materials: List[str]) -> DressItem:
    style_context = get_style_context(event_context)
    dress_style = DRESS_STYLES[style_context]
    return DressItem(
        type='dress',
        color=random.choice(user_profile.color_preferences) if user_profile.color_preferences else 'black',
        material=random.choice(available_materials),
        fit=random.choice(user_profile.fit_preferences) if user_profile.fit_preferences else 'regular',
        style=style_context,
        length=random.choice(dress_style['lengths']),
        neckline=random.choice(dress_style['necklines']),
        sleeve_type=random.choice(dress_style['sleeve_types']),
    )


def should_use_dress(event_context: OutfitEventContext) -> bool:
    """Decide between a dress and a top with a bottom."""
    if event_context.formality_level >= 7:
        return random.random() < 0.7
    if event_context.season.lower() == 'summer':
        return random.random() < 0.6
    if event_context.event_type.lower() in ['party', 'cocktail', 'wedding']:
        return random.random() < 0.8
    return random.random() < 0.3


def generate_complete_outfit(request: CompleteOutfitRequest) -> CompleteOutfit:
    """Build a complete outfit. Raises MaterialSelectionError for an unknown season."""
    event = request.event_context
    profile = request.user_profile
    available_materials = get_material_context(event)
    if not available_materials:
        raise MaterialSelectionError(f"No materials suit {event.season}")
    materials = list(available_materials)

    top = bottom = dress = legwear = None
    if should_use_dress(event):
        dress = get_appropriate_dress(event, profile, available_materials)
        legwear = get_appropriate_legwear(event, profile)
    else:
        top = generate_outfit_item('top', request, available_materials)
        bottom = generate_outfit_item('bottom', request, available_materials)
        for item in (top, bottom):
            if item.material not in materials:
                materials.append(item.material)
    shoes = get_appropriate_shoe_type(event, profile)

    style = get_style_context(event)
    return CompleteOutfit(
        style_preferences=profile.style_preferences,
        color_preferences=profile.color_preferences,
        materials=materials,
        occasion=event.event_type,
        season=event.season.lower(),
        formality_level=max(event.formality_level, STYLE_MIN_FORMALITY[style]),
        comfort_level=profile.comfort_level,
        top=top,
        bottom=bottom,
        dress=dress,
        legwear=legwear,
        shoes=shoes,
    )
