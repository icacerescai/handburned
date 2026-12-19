# Use an open window as a screen reader would: press buttons by name and wait for texts.
# Each step is "press=regex", "see=regex" or "close=regex", for a window.
# Prints what it found, and fails if something is missing.
param([int]$Id, [int]$Seconds = 150, [string[]]$Steps)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$ui = [Windows.Automation.AutomationElement]
$mine = New-Object Windows.Automation.PropertyCondition($ui::ProcessIdProperty, $Id)
$limit = (Get-Date).AddSeconds($Seconds)

function Find-Named([string]$Pattern) {
    while ((Get-Date) -lt $limit) {
        $there = @()
        foreach ($window in $ui::RootElement.FindAll('Children', $mine)) {
            foreach ($item in $window.FindAll('Subtree', [Windows.Automation.Condition]::TrueCondition)) {
                $there += $item.Current.Name
                if ($item.Current.Name -match $Pattern -and -not $item.Current.IsOffscreen) { return $item }
            }
        }
        Start-Sleep -Milliseconds 300
    }
    throw "never on the screen: $Pattern. There was: $($there -join ' / ')"
}

foreach ($step in $Steps) {
    $verb, $pattern = $step -split '=', 2
    $item = Find-Named $pattern
    Write-Output "$verb $($item.Current.Name)"
    switch ($verb) {
        'press' { $item.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke() }
        'close' { $item.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close() }
    }
}
