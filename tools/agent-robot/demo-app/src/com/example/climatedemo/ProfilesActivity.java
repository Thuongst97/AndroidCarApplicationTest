package com.example.climatedemo;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.TextView;

/**
 * Many buttons that look the same: every profile has an edit and a delete icon, without id,
 * text or description. There is no row container either, all views have the same parent.
 */
public class ProfilesActivity extends Activity {
    private static final String[] NAMES = {"Profile1", "Profile2", "Profile3", "Profile4", "Profile5"};

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(16, 20, 24));
        TextView status = text(root, "Profiles", 40, 16);
        for (int i = 0; i < NAMES.length; i++) {
            String name = NAMES[i];
            int y = 80 + i * 64;
            text(root, name, 40, y + 14);
            icon(root, android.R.drawable.ic_menu_edit, 360, y).setOnClickListener(v -> status.setText("Edit " + name));
            icon(root, android.R.drawable.ic_menu_delete, 430, y).setOnClickListener(v -> status.setText("Deleted " + name));
        }
        setContentView(root);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private TextView text(FrameLayout root, String value, int x, int y) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(20);
        view.setTextColor(Color.WHITE);
        place(root, view, x, y, 300, 32);
        return view;
    }

    private ImageButton icon(FrameLayout root, int picture, int x, int y) {
        ImageButton view = new ImageButton(this);
        view.setImageResource(picture);
        place(root, view, x, y, 60, 56);
        return view;
    }

    private void place(FrameLayout root, android.view.View view, int x, int y, int width, int height) {
        FrameLayout.LayoutParams at = new FrameLayout.LayoutParams(dp(width), dp(height));
        at.leftMargin = dp(x);
        at.topMargin = dp(y);
        root.addView(view, at);
    }
}
