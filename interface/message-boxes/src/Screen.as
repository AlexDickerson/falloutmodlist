package
{
	import flash.display.MovieClip;
	import flash.display.Sprite;

	// What both files share. The game gives everything in Menu_mc the HUD color, by a filter on it, so what should have
	// that color is drawn white in there. White and dark parts lie in back and front, outside of it.
	public class Screen extends Sprite
	{
		public var back:Sprite = new Sprite();
		public var Menu_mc:MovieClip;		// the game looks for this name
		public var front:Sprite = new Sprite();

		public function Screen(a_menu:MovieClip)
		{
			super();
			Menu_mc = a_menu;
			Menu_mc.name = "Menu_mc";
			addChild(back);
			addChild(Menu_mc);
			front.mouseEnabled = front.mouseChildren = false;
			addChild(front);
		}
	}
}
