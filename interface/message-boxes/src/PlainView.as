package
{
	import flash.display.Sprite;
	import flash.events.MouseEvent;
	import flash.text.TextField;
	import flash.text.TextFormat;

	// Text and answers without any design.
	public class PlainView extends Sprite
	{
		private static const ROWS:int = 10;
		private var box:Object;
		private var rows:Array = [];
		private var texts:Array = [];
		private var first:int = 0;

		public function PlainView(a_box:Object) { super(); box = a_box; }

		public function show(a_body:String, a_answers:Array, a_selected:int):void
		{
			while (numChildren > 0) { removeChildAt(0); }
			rows = [];
			texts = [];
			first = 0;
			var i:int;
			for (i = 0; i < a_answers.length; i++) { texts.push(a_answers[i].text); }
			if (texts.length == 0) { texts.push("$OK"); }

			var body:TextField = field(560, true);
			body.htmlText = a_body;
			addChild(body);
			var top:Number = 20 + body.textHeight + 20;
			for (i = 0; i < Math.min(texts.length, ROWS); i++) {
				var row:Sprite = new Sprite();
				row.addChild(field(560, false));
				row.y = top + i * 28;
				row.name = String(i);
				row.mouseChildren = false;
				row.addEventListener(MouseEvent.MOUSE_OVER, onOver);
				row.addEventListener(MouseEvent.CLICK, onClick);
				rows.push(row);
				addChild(row);
			}
			var height:Number = top + rows.length * 28 + 20;
			graphics.clear();
			graphics.beginFill(0x000000, 0.9);
			graphics.drawRect(0, 0, 600, height);
			graphics.endFill();
			x = 340;
			y = (720 - height) / 2;
			Look.cover(box.BGRect_mc, x, y, 600, height);
			select(a_selected);
		}

		public function select(a_index:int):void
		{
			first = Math.max(Math.min(first, a_index), a_index - ROWS + 1);
			for (var i:int = 0; i < rows.length; i++) {
				TextField(rows[i].getChildAt(0)).text = (first + i == a_index ? "> " : "  ") + texts[first + i];
			}
		}

		private function onOver(a_event:MouseEvent):void { box.choose(first + int(a_event.currentTarget.name)); }
		private function onClick(a_event:MouseEvent):void { box.answer(first + int(a_event.currentTarget.name)); }

		private function field(a_width:Number, a_wrap:Boolean):TextField
		{
			var text:TextField = new TextField();
			text.defaultTextFormat = new TextFormat("$MAIN_Font", 20, 0xffffff);
			text.selectable = false;
			text.x = 20;
			text.y = a_wrap ? 20 : 0;
			text.width = a_width;
			text.height = a_wrap ? 600 : 28;
			text.wordWrap = text.multiline = a_wrap;
			return text;
		}
	}
}
