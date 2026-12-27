package
{
	// The file the game loads as Interface\MessageBoxMenu.swf.
	public class MessageBoxMenu extends Screen
	{
		public function MessageBoxMenu()
		{
			super(new Box());
			Box(Menu_mc).draw(back, front);
		}
	}
}
