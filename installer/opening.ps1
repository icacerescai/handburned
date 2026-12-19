# How long the program takes to be usable: its first button is there and the drawing has gone.
# With -Skip a key is sent as soon as the window exists, which ends the drawing.
# With -Simulated no drive is touched. Prints one line for each start: milliseconds until the window, and until it can be used.
param([string]$Program, [string]$Name, [int]$Times = 1, [switch]$Skip, [switch]$Simulated)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$post = '[DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr w, uint m, IntPtr a, IntPtr b);'
$user = Add-Type -MemberDefinition $post -Name User -Namespace Check -PassThru
$ui = [Windows.Automation.AutomationElement]

function Named([string[]]$Names) {
    $each = $Names | ForEach-Object { New-Object Windows.Automation.PropertyCondition($ui::NameProperty, $_) }
    if ($Names.Count -eq 1) { return $each }
    New-Object Windows.Automation.OrCondition([Windows.Automation.Condition[]]$each)
}
$button = Named 'Choose folder', 'Elegir carpeta'
$drawing = Named $Name

for ($turn = 0; $turn -lt $Times; $turn++) {
    while (-not $Simulated -and (Get-Process cdrdao -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 300 }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $process = if ($Simulated) { [Diagnostics.Process]::Start($Program, '--simulated') } else { [Diagnostics.Process]::Start($Program) }
    $mine = New-Object Windows.Automation.AndCondition($drawing,
        (New-Object Windows.Automation.PropertyCondition($ui::ProcessIdProperty, $process.Id)))
    $window = $null
    while (-not $window) {
        if ($clock.Elapsed.TotalSeconds -gt 60) { throw 'no window' }
        $window = $ui::RootElement.FindFirst('Children', $mine)
    }
    $seen = $clock.ElapsedMilliseconds
    if ($Skip) {
        $handle = [IntPtr]$window.Current.NativeWindowHandle
        [void]$user::PostMessageW($handle, 0x100, [IntPtr]0x10, [IntPtr]0x2A0001)  # Shift, which does nothing else
    }
    do {
        if ($clock.Elapsed.TotalSeconds -gt 60) { $process.Kill(); throw 'it never was ready' }
        # Asked again each time: the first answer is from before Qt describes its window.
        $window = $ui::RootElement.FindFirst('Children', $mine)
        $waiting = -not $window -or $window.FindFirst('Children', $drawing) -or
            -not $window.FindFirst('Descendants', $button)
    } while ($waiting)
    Write-Output "$seen $($clock.ElapsedMilliseconds)"
    $window.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close()
    if (-not $process.WaitForExit(20000)) { $process.Kill(); throw 'it did not close' }
}
