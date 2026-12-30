package com.example.climatedemo;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

public class HomeActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.home);
        findViewById(R.id.open_climate).setOnClickListener(
                v -> startActivity(new Intent(this, ClimateActivity.class)));
    }
}
