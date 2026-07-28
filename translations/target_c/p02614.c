#include <stdio.h>
#define bit(n,m)(((n)>>(m))&1)

char s[9][9];
int main(){
	int h,w,k;
	scanf("%d%d%d",&h,&w,&k);
	for(int i=0;i<h;i++)scanf(" %s",s[i]);
	
	int ans=0;
	for(int hh=0;hh<1<<h;hh++)for(int ww=0;ww<1<<w;ww++){
		int cnt=0;
		for(int i=0;i<h;i++)for(int j=0;j<w;j++)if(s[i][j]=='#'&&!bit(hh,i)&&!bit(ww,j))cnt++;
		if(cnt==k)ans++;
	}
	printf("%d",ans);
}