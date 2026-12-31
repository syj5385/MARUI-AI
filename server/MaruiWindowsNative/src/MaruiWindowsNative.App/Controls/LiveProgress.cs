using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;
using System.Windows.Threading;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Controls;

internal sealed class LiveProgress : StackPanel
{
    private readonly DispatcherTimer _clock = new() { Interval = TimeSpan.FromSeconds(1) };
    private readonly TextBlock _heading = new() { FontWeight = FontWeights.SemiBold };
    private readonly TextBlock _elapsed = new() { Margin = new Thickness(6,0,0,0) };
    private readonly TextBlock _status = new() { TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0,3,0,0) };
    private readonly StackPanel _dots = new() { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
    private readonly TurnProgress _state;

    public LiveProgress(TurnProgress state, Button stop)
    {
        _state = state;
        var line = new DockPanel();
        DockPanel.SetDock(stop, Dock.Right);
        line.Children.Add(stop);
        _heading.SetResourceReference(TextBlock.ForegroundProperty, "TextMainBrush");
        _elapsed.SetResourceReference(TextBlock.ForegroundProperty, "TextMutedBrush");
        _status.SetResourceReference(TextBlock.ForegroundProperty, "TextMutedBrush");
        System.Windows.Automation.AutomationProperties.SetLiveSetting(_status, System.Windows.Automation.AutomationLiveSetting.Polite);
        var left = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        left.Children.Add(_heading);
        for (int i = 0; i < 3; i++)
        {
            var dot = new Ellipse { Width = 5, Height = 5, Margin = new Thickness(4, 0, 0, 0), RenderTransform = new TranslateTransform() };
            dot.SetResourceReference(Shape.FillProperty, "PrimaryBrush");
            _dots.Children.Add(dot);
        }
        left.Children.Add(_dots);
        left.Children.Add(_elapsed);
        line.Children.Add(left);
        Children.Add(line);
        Children.Add(_status);
        Margin = new Thickness(0, 1, 0, 5);
        _clock.Tick += (_, _) => Tick();
        Loaded += (_, _) => { Tick(); _clock.Start(); Animate(true); };
        Unloaded += (_, _) => { _clock.Stop(); Animate(false); };
        Update();
    }

    private void Tick() => _elapsed.Text = _state.Elapsed(DateTimeOffset.UtcNow);

    public void Update()
    {
        _heading.Text = _state.Heading;
        _status.Text = _state.Detail;
        _status.ToolTip = _status.Text;
        Tick();
    }

    private void Animate(bool active)
    {
        for (int i=0; i<_dots.Children.Count; i++)
        {
            var dot = (Ellipse)_dots.Children[i];
            var offset = (TranslateTransform)dot.RenderTransform;
            if (!active || !SystemParameters.ClientAreaAnimation)
            {
                offset.BeginAnimation(TranslateTransform.YProperty, null);
                dot.BeginAnimation(OpacityProperty, null);
                continue;
            }
            DoubleAnimationUsingKeyFrames Bounce(double rest, double peak)
            {
                var animation = new DoubleAnimationUsingKeyFrames
                {
                    BeginTime = TimeSpan.FromMilliseconds(180 * i),
                    Duration = TimeSpan.FromMilliseconds(1200),
                    RepeatBehavior = RepeatBehavior.Forever
                };
                animation.KeyFrames.Add(new LinearDoubleKeyFrame(rest, TimeSpan.Zero));
                animation.KeyFrames.Add(new EasingDoubleKeyFrame(peak, TimeSpan.FromMilliseconds(360), new SineEase { EasingMode=EasingMode.EaseInOut }));
                animation.KeyFrames.Add(new EasingDoubleKeyFrame(rest, TimeSpan.FromMilliseconds(720), new SineEase { EasingMode=EasingMode.EaseInOut }));
                return animation;
            }
            offset.BeginAnimation(TranslateTransform.YProperty, Bounce(0,-4));
            dot.BeginAnimation(OpacityProperty, Bounce(.4,1));
        }
    }
}
