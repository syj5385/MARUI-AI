using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using MaruiWindowsNative.App.Platform;

namespace MaruiWindowsNative.App.Controls;

/// <summary>
/// Renders a themed aurora / glowing border around visualization cards and secure input forms
/// while they are preparing (mirrors Android CardGlow.java).
/// </summary>
public sealed class CardGlowBorder : Border
{
    private readonly ThemeManager _theme;
    private Storyboard? _glowStoryboard;
    private bool _glowing;
    private bool _cover;

    public CardGlowBorder(ThemeManager theme)
    {
        _theme = theme;
        CornerRadius = new CornerRadius(16);
        BorderThickness = new Thickness(1);
        Background = Brushes.Transparent;
        BorderBrush = ThemeManager.ToBrush(_theme.Current.Border);
    }

    public void SetGlowing(bool active, bool cover = false)
    {
        if (_glowing == active && !_cover && !cover) return;
        _cover = cover;
        _glowing = active;
        if (active)
        {
            var t = _theme.Current;
            var p = ThemeManager.ToWpfColor(t.Primary);
            var s = ThemeManager.ToWpfColor(t.Secondary);
            var brush = new LinearGradientBrush
            {
                StartPoint = new Point(0, 0),
                EndPoint = new Point(1, 1),
                GradientStops =
                {
                    new GradientStop(p, 0.0),
                    new GradientStop(s, 0.5),
                    new GradientStop(p, 1.0)
                }
            };
            BorderBrush = brush;
            BorderThickness = new Thickness(2);
            Background = ThemeManager.ToBrush(t.PrimarySoft.WithAlpha(65));

            var anim = new DoubleAnimation(0.55, 1.0, TimeSpan.FromMilliseconds(950))
            {
                AutoReverse = true,
                RepeatBehavior = RepeatBehavior.Forever
            };
            _glowStoryboard = new Storyboard();
            Storyboard.SetTarget(anim, this);
            Storyboard.SetTargetProperty(anim, new PropertyPath(OpacityProperty));
            _glowStoryboard.Children.Add(anim);
            _glowStoryboard.Begin();
        }
        else
        {
            _glowStoryboard?.Stop();
            _glowStoryboard = null;
            Opacity = 1.0;
            BorderThickness = new Thickness(1);
            BorderBrush = cover ? Brushes.Black : ThemeManager.ToBrush(_theme.Current.Border);
            Background = cover ? Brushes.White : Brushes.Transparent;
        }
    }
}
