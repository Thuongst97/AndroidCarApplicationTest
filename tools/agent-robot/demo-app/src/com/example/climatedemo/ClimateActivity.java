package com.example.climatedemo;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

public class ClimateActivity extends Activity {
    private double temperature = 21.0;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.climate);
        findViewById(R.id.temp_up).setOnClickListener(v -> change(getResources().getBoolean(R.bool.broken) ? 0 : 0.5));
        findViewById(R.id.temp_down).setOnClickListener(v -> change(-0.5));
        change(0);
    }

    private void change(double by) {
        temperature += by;
        ((TextView) findViewById(R.id.temp)).setText(String.format(java.util.Locale.US, "%.1f°", temperature));
    }
}
