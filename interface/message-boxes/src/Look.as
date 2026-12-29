package
{
	import flash.display.Graphics;
	import flash.display.Sprite;
	import flash.events.MouseEvent;
	import flash.text.TextField;
	import flash.text.TextFormat;

	// The look of our panel, without the device around it: dark glass between two hooked lines, and a selection bar with an
	// arrow. The values are those of the panel's panel.css, where 1 rem is 12.8 of our 1280 units.
	public class Look
	{
		public static const REM:Number = 12.8;
		public static const WIDE:Number = 1280;
		public static const HIGH:Number = 720;
		public static const WHITE:uint = 0xf2f2ee;
		public static const DIM:uint = 0xa9aca6;
		public static const INK:uint = 0x041004;
		public static const HUD:uint = 0xffffff;	// in Menu_mc
		public static const LINE:Number = 2;
		public static const KEYS:Number = 2.1 * REM;		// height
		private static const HOOK:Number = 9.6;

		// One line, or a paragraph if a_width is given.
		public static function text(a_parent:Sprite, a_size:Number, a_color:uint, a_bold:Boolean = false, a_width:Number = 0):TextField
		{
			var field:TextField = new TextField();
			var format:TextFormat = new TextFormat(a_bold ? "IronManBold" : "IronMan", a_size, a_color);
			format.letterSpacing = -0.045 * a_size;
			field.embedFonts = true;
			field.defaultTextFormat = format;
			field.selectable = field.mouseEnabled = false;
			field.width = a_width > 0 ? a_width + 4 : 600;
			field.height = a_size * 1.4 + 4;
			field.wordWrap = field.multiline = a_width > 0;
			a_parent.addChild(field);
			return field;
		}

		// The English for a button the game passes as a translation key, such as $OK. The game's own translation of a key
		// drew as blocks in our font, one per letter, so the box writes the words itself. An unknown key loses its "$".
		public static function words(a_text:String):String
		{
			if (!a_text || a_text.charAt(0) != "$" || a_text.length < 2 || a_text.indexOf(" ") >= 0) { return a_text; }
			var known:Object = { OK: "OK", CANCEL: "Cancel", YES: "Yes", NO: "No" };
			var key:String = a_text.substr(1);
			return known.hasOwnProperty(key.toUpperCase()) ? known[key.toUpperCase()] : key;
		}

		// Puts a line's left edge (a_align 0), middle (0.5) or right edge (1) at a_x, and its middle at a_y.
		public static function place(a_field:TextField, a_x:Number, a_y:Number, a_align:Number = 0):void
		{
			a_field.x = a_x - 2 - a_field.textWidth * a_align;
			a_field.y = a_y - 2 - a_field.textHeight / 2;
		}

		public static function shrink(a_field:TextField, a_width:Number):void
		{
			// A text field may round its size, so this counts by itself.
			var format:TextFormat = a_field.getTextFormat();
			for (var size:int = int(format.size); size > 8 && a_field.textWidth > a_width; size--) {
				format.size = size;
				format.letterSpacing = -0.045 * size;
				a_field.setTextFormat(format);
			}
		}

		public static function rect(a_to:Graphics, a_color:uint, a_x:Number, a_y:Number, a_width:Number, a_height:Number, a_alpha:Number = 1):void
		{
			a_to.beginFill(a_color, a_alpha);
			a_to.drawRect(a_x, a_y, a_width, a_height);
			a_to.endFill();
		}

		public static function polygon(a_to:Graphics, a_color:uint, a_points:Array):void
		{
			a_to.beginFill(a_color);
			a_to.moveTo(a_points[0], a_points[1]);
			for (var i:int = 2; i < a_points.length; i += 2) {
				a_to.lineTo(a_points[i], a_points[i + 1]);
			}
			a_to.lineTo(a_points[0], a_points[1]);
			a_to.endFill();
		}

		public static function glass(a_to:Graphics, a_x:Number, a_y:Number, a_width:Number, a_height:Number):void
		{
			rect(a_to, 0x050c07, a_x, a_y, a_width, a_height, 0.9);
		}

		// The two lines. a_from and a_until leave room for a title in the upper one.
		public static function frame(a_to:Graphics, a_x:Number, a_y:Number, a_width:Number, a_height:Number, a_from:Number = 0, a_until:Number = 0):void
		{
			var right:Number = a_x + a_width, bottom:Number = a_y + a_height;
			if (a_until > a_from) {
				rect(a_to, HUD, a_x, a_y, a_from, LINE);
				rect(a_to, HUD, a_x + a_until, a_y, a_width - a_until, LINE);
			} else {
				rect(a_to, HUD, a_x, a_y, a_width, LINE);
			}
			rect(a_to, HUD, a_x, bottom - LINE, a_width, LINE);
			for each (var x:Number in [a_x, right - LINE]) {
				rect(a_to, HUD, x, a_y + LINE, LINE, HOOK - LINE);
				rect(a_to, HUD, x, bottom - HOOK, LINE, HOOK - LINE);
			}
		}

		public static function bar(a_to:Graphics, a_x:Number, a_y:Number, a_width:Number, a_height:Number):void
		{
			var middle:Number = a_y + a_height / 2, bottom:Number = a_y + a_height, left:Number = a_x - 0.7 * REM, arrow:Number = a_x - 1.45 * REM, wide:Number = 1.15 * REM;
			polygon(a_to, HUD, [left, middle, left + 0.8 * REM, a_y, a_x + a_width, a_y, a_x + a_width, bottom, left + 0.8 * REM, bottom]);
			polygon(a_to, HUD, [arrow, middle, arrow + 0.75 * wide, a_y, arrow + wide, a_y, arrow + 0.25 * wide, middle, arrow + wide, bottom, arrow + 0.75 * wide, bottom]);
		}

		// The game only shows what lies within the bounds of certain clips. This gives a clip those bounds, with a fill that
		// can't be seen but isn't left out for having no opacity at all.
		public static function cover(a_clip:Sprite, a_x:Number, a_y:Number, a_width:Number, a_height:Number):void
		{
			a_clip.graphics.clear();
			rect(a_clip.graphics, 0, a_x, a_y, a_width, a_height, 1 / 255);
		}

		// An area for the mouse that can't be seen.
		public static function area(a_parent:Sprite, a_x:Number, a_y:Number, a_width:Number, a_height:Number, a_click:Function, a_over:Function = null):void
		{
			var area:Sprite = new Sprite();
			rect(area.graphics, 0, 0, 0, a_width, a_height, 1 / 255);
			area.x = a_x;
			area.y = a_y;
			area.addEventListener(MouseEvent.CLICK, function(a_event:MouseEvent):void { a_click(); });
			if (a_over != null) {
				area.addEventListener(MouseEvent.MOUSE_OVER, function(a_event:MouseEvent):void { a_over(a_event); });
				area.addEventListener(MouseEvent.MOUSE_MOVE, function(a_event:MouseEvent):void { a_over(a_event); });
			}
			a_parent.addChild(area);
		}

		// The keys below a box, as [ E CHOOSE ]. a_keys has { key, does, click }.
		public static function keys(a_back:Sprite, a_hud:Sprite, a_front:Sprite, a_y:Number, a_keys:Array):void
		{
			const SIZE:Number = 1.2 * REM, PAD:Number = REM, GAP:Number = 0.55 * REM, HEIGHT:Number = KEYS, SIDE:Number = 0.5 * REM;
			var made:Array = [], all:Number = -0.5 * REM;
			for each (var k:Object in a_keys) {
				var key:TextField = text(a_front, SIZE, DIM, true);
				key.text = k.key;
				var does:TextField = text(a_hud, SIZE, HUD, true);
				does.text = k.does;
				var width:Number = PAD * 2 + key.textWidth + GAP + does.textWidth;
				made.push({ key: key, does: does, width: width, click: k.click });
				all += width + 0.5 * REM;
			}
			var x:Number = (WIDE - all) / 2;
			for each (var m:Object in made) {
				glass(a_back.graphics, x, a_y, m.width, HEIGHT);
				for each (var left:Number in [x, x + m.width - SIDE]) {
					rect(a_hud.graphics, HUD, left, a_y, SIDE, LINE);
					rect(a_hud.graphics, HUD, left, a_y + HEIGHT - LINE, SIDE, LINE);
				}
				rect(a_hud.graphics, HUD, x, a_y + LINE, LINE, HEIGHT - 2 * LINE);
				rect(a_hud.graphics, HUD, x + m.width - LINE, a_y + LINE, LINE, HEIGHT - 2 * LINE);
				place(m.key, x + PAD, a_y + HEIGHT / 2);
				place(m.does, x + m.width - PAD, a_y + HEIGHT / 2, 1);
				if (m.click != null) {
					area(a_hud, x, a_y, m.width, HEIGHT, m.click);
				}
				x += m.width + 0.5 * REM;
			}
		}

		public static function empty(a_sprite:Sprite):void
		{
			a_sprite.graphics.clear();
			while (a_sprite.numChildren > 0) {
				a_sprite.removeChildAt(0);
			}
		}
	}
}
