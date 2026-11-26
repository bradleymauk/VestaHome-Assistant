import {UI_LABELS} from './shared-labels.js';

// Stable identity selects presentation text only; wire names and user names stay intact.
const assets=new Map([
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0001',UI_LABELS.GraphicColorField],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0002',UI_LABELS.GraphicBirthdayCandle],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0003',UI_LABELS.GraphicBirthdayCake],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0004',UI_LABELS.GraphicBirthdayBalloons],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0005',UI_LABELS.GraphicSportsScoreboard],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0006',UI_LABELS.GraphicSportsPennant],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0007',UI_LABELS.GraphicSportsFootballField],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0008',UI_LABELS.GraphicMusicGuitar],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0009',UI_LABELS.GraphicHolidayTree],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000a',UI_LABELS.GraphicHolidayHeart],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000b',UI_LABELS.GraphicHolidayFireworks],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000c',UI_LABELS.GraphicHolidayUnitedStatesFlag],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000d',UI_LABELS.GraphicHolidayTurkey],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000e',UI_LABELS.GraphicHolidayPumpkin],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b000f',UI_LABELS.GraphicHolidayWitchHat],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0010',UI_LABELS.GraphicHolidayBlackCat],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0011',UI_LABELS.GraphicHolidayEaster],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0012',UI_LABELS.GraphicHolidayValentinesDay],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0013',UI_LABELS.GraphicWeatherSunny],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0014',UI_LABELS.GraphicWeatherPartlyCloudy],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0015',UI_LABELS.GraphicWeatherCloudy],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0016',UI_LABELS.GraphicWeatherRain],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0017',UI_LABELS.GraphicWeatherThunderstorm],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0018',UI_LABELS.GraphicWeatherSnow],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b0019',UI_LABELS.GraphicWeatherWindy],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b001a',UI_LABELS.GraphicFoodCoffee],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b001b',UI_LABELS.GraphicFoodWine],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b001c',UI_LABELS.GraphicFoodBeer],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b001d',UI_LABELS.GraphicFoodMargarita],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74b001e',UI_LABELS.GraphicFoodCheeseburger],
]);
const categories=new Map([
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0002',["Color",UI_LABELS.GraphicCategoryColor]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0003',["Birthday",UI_LABELS.GraphicCategoryBirthday]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0004',["Sports",UI_LABELS.GraphicCategorySports]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0005',["Music",UI_LABELS.GraphicCategoryMusic]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0006',["Holidays",UI_LABELS.GraphicCategoryHolidays]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0007',["Weather",UI_LABELS.GraphicCategoryWeather]],
  ['b34fa6e0-4d76-4fcb-9f82-51dad74a0008',["Food",UI_LABELS.GraphicCategoryFood]],
]);
export const catalogBoardName=item=>item.is_original===true?(assets.get(item.id)??item.name):item.name;
export function catalogCategoryName(item) {
  const row=categories.get(item.id);
  return row&&item.name===row[0]?row[1]:item.name;
}
